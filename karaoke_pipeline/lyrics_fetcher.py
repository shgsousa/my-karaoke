"""
Lyrics Fetcher Module

Handles searching and downloading lyrics from Genius.com using the lyricsgenius library.
"""

from typing import Optional
import re
import lyricsgenius
from karaoke_pipeline.config import GENIUS_ACCESS_TOKEN

class LyricsFetcher:
    def __init__(self, access_token: Optional[str] = None):
        """
        Initialize the LyricsFetcher.
        
        Args:
            access_token: Genius API Access Token. Defaults to config value.
        """
        self.token = access_token or GENIUS_ACCESS_TOKEN
        self.client = None
        
        if self.token:
            self.client = lyricsgenius.Genius(
                self.token,
                verbose=False,
                remove_section_headers=True,
                skip_non_songs=True
            )

    def fetch_lyrics(self, title: str, artist: str) -> Optional[str]:
        """
        Search for and download lyrics for a given song.
        
        Args:
            title: Song title
            artist: Artist name
            
        Returns:
            Cleaned lyrics text or None if not found/error
        """
        if not self.client:
            print("⚠ Genius API token not set. Skipping lyrics fetch.")
            return None
            
        try:
            print(f"   🔍 Searching Genius for: {artist} - {title}...")
            # Search for the song
            song = self.client.search_song(title, artist)
            
            if song:
                print(f"   ✓ Found lyrics on Genius: {song.title} by {song.artist}")
                
                # Clean up the lyrics further if needed
                lyrics = self._clean_lyrics(song.lyrics)
                return lyrics
            else:
                print(f"   ⚠ Lyrics not found on Genius.")
                return None
                
        except Exception as e:
            print(f"   ⚠ Lyrics fetch failed: {e}")
            return None

    def _clean_lyrics(self, lyrics: str) -> str:
        """
        Clean raw lyrics from Genius.
        
        Removes:
        - Metadata/Contributor lines at the start (e.g. "Song Lyrics")
        - Embed artifacts at the end (e.g. "123Embed")
        - Remaining section headers like [Chorus] if lyricsgenius missed some
        """
        # Remove potential header line like "Song Title Lyrics"
        lyrics = re.sub(r"^.*? Lyrics\n", "", lyrics)
        
        # Remove [Chorus], [Verse 1], etc.
        lyrics = re.sub(r"\[.*?\]", "", lyrics)
        
        # Remove empty lines (multiple newlines)
        lyrics = re.sub(r"\n\n+", "\n", lyrics)
        
        # Remove Genius "Embed" artifact at the end (often "12Embed" or just "Embed")
        # Usually looks like "...last line\n123Embed"
        lyrics = re.sub(r"\d*Embed$", "", lyrics)
        
        return lyrics.strip()
