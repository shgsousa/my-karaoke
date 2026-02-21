#!/usr/bin/env python3
import sqlite3
import json
import logging
from pathlib import Path
from karaoke_pipeline.config import DATABASE_PATH, VAULT_PATH
from karaoke_pipeline.fingerprint import lookup_metadata

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def update_song_artwork():
    """Update existing songs with missing cover art."""
    if not DATABASE_PATH.exists():
        logger.error(f"Database not found at {DATABASE_PATH}")
        return

    logger.info("Connecting to database...")
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    try:
        # Find songs with missing cover art
        cursor.execute("""
            SELECT song_id, title, artist, chromaprint_fp, duration_sec, musicbrainz_id, cover_art_url 
            FROM songs 
            WHERE cover_art_url IS NULL OR cover_art_url = ''
        """)
        songs = cursor.fetchall()
        
        if not songs:
            logger.info("No songs found missing cover art.")
            return

        logger.info(f"Found {len(songs)} songs missing cover art.")
        
        updated_count = 0
        
        for song in songs:
            song_id_str = song['song_id']
            title = song['title']
            artist = song['artist']
            fp = song['chromaprint_fp']
            duration = song['duration_sec']
            
            logger.info(f"Processing: {title} - {artist} ({song_id_str})")
            
            try:
                # Lookup metadata using stored fingerprint
                metadata = lookup_metadata(
                    audio_path=None,
                    fingerprint=fp,
                    duration=duration
                )
                
                # If AcoustID failed or returned no artwork, try searching MusicBrainz by Title/Artist directly
                if not metadata or not metadata.get('cover_art_url'):
                    logger.info("  AcoustID lookup failed/no art. Trying MusicBrainz search by Title/Artist...")
                    try:
                        import musicbrainzngs
                        musicbrainzngs.set_useragent("karaoke-pipeline", "0.1.0")
                        
                        search_result = musicbrainzngs.search_recordings(query=title, artist=artist, limit=5)
                        
                        found_art = False
                        if search_result.get('recording-list'):
                            # Check top results for cover art
                            for rec in search_result['recording-list']:
                                rec_id = rec.get('id')
                                releases = rec.get('release-list', [])
                                
                                # Iterate releases to find art
                                for rel in releases:
                                    rel_id = rel.get('id')
                                    try:
                                        image_list = musicbrainzngs.get_image_list(rel_id)
                                        if image_list.get('images'):
                                            for img in image_list['images']:
                                                if img.get('front'):
                                                    cover_art_url = img.get('image')
                                                    logger.info(f"  Found artwork via search: {cover_art_url}")
                                                    
                                                    # We found art! Let's use this.
                                                    found_art = True
                                                    
                                                    # Construct a minimal metadata object for the update block below
                                                    if not metadata:
                                                        metadata = {}
                                                    metadata['cover_art_url'] = cover_art_url
                                                    break
                                        if found_art: break
                                    except Exception:
                                        continue
                                if found_art: break
                                
                    except Exception as e:
                        logger.warning(f"  MusicBrainz search failed: {e}")

                if metadata and metadata.get('cover_art_url'):
                    cover_art_url = metadata['cover_art_url']
                    logger.info(f"  Found artwork: {cover_art_url}")
                    
                    # Update Database
                    cursor.execute(
                        "UPDATE songs SET cover_art_url = ? WHERE song_id = ?",
                        (cover_art_url, song_id_str)
                    )
                    
                    # Update Vault JSON
                    json_path = VAULT_PATH / song_id_str / "metadata.json"
                    if json_path.exists():
                        try:
                            with open(json_path, 'r') as f:
                                data = json.load(f)
                            
                            data['cover_art_url'] = cover_art_url
                            
                            with open(json_path, 'w') as f:
                                json.dump(data, f, indent=2)
                            logger.info("  Updated metadata.json")
                        except Exception as e:
                            logger.error(f"  Failed to update JSON for {song_id_str}: {e}")
                    else:
                        logger.warning(f"  metadata.json not found at {json_path}")
                        
                    updated_count += 1
                else:
                    logger.info("  No artwork found.")
                    
            except Exception as e:
                logger.error(f"  Error processing {song_id_str}: {e}")
        
        conn.commit()
        logger.info(f"Finished. Updated {updated_count} songs.")

    except Exception as e:
        logger.error(f"Database error: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    update_song_artwork()
