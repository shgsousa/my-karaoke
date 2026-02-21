"""
Quick test to verify language parameter functionality.
"""

from karaoke_pipeline.main import WhisperXTranscriber, KaraokePipeline


def test_language_parameter_in_transcriber():
    """Test that language parameter is properly stored in WhisperXTranscriber."""
    # Test with no language (auto-detect)
    transcriber1 = WhisperXTranscriber(language=None)
    assert transcriber1.language is None
    
    # Test with English
    transcriber2 = WhisperXTranscriber(language="en")
    assert transcriber2.language == "en"
    
    # Test with Spanish
    transcriber3 = WhisperXTranscriber(language="es")
    assert transcriber3.language == "es"
    
    print("✓ WhisperXTranscriber language parameter works correctly")


def test_language_parameter_in_pipeline():
    """Test that language parameter is passed through KaraokePipeline."""
    # Test with no language
    pipeline1 = KaraokePipeline(language=None, use_vault=False)
    assert pipeline1.transcriber.language is None
    
    # Test with various languages to demonstrate language-agnostic functionality
    for lang_code in ["en", "es", "pt", "fr", "de", "ja"]:
        pipeline = KaraokePipeline(language=lang_code, use_vault=False)
        assert pipeline.transcriber.language == lang_code
    
    print("✓ KaraokePipeline language parameter propagates correctly")


if __name__ == "__main__":
    test_language_parameter_in_transcriber()
    test_language_parameter_in_pipeline()
    print("\n✅ All language parameter tests passed!")
