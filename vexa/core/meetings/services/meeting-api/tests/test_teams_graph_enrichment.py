"""Tests for Teams speaker diarization via Microsoft Graph."""
import pytest
from meeting_api.collector.teams_graph import (
    extract_speakers_from_transcript_content,
    extract_speaker_turns_with_times,
)


class TestExtractSpeakersFromTranscript:
    """Test speaker extraction from Teams transcript content."""

    def test_standard_transcript_format(self):
        """Extract speakers from standard Teams transcript format."""
        content = """\
Rahul Sharma: [00:15] Hello everyone, welcome to the meeting
Priya Nair: [00:20] Thanks Rahul, great to be here
Rahul Sharma: [00:25] Let's start with the agenda"""

        speakers = extract_speakers_from_transcript_content(content)
        assert "Rahul Sharma" in speakers
        assert "Priya Nair" in speakers
        assert len(speakers) == 2

    def test_empty_content(self):
        """Empty content returns empty set."""
        assert extract_speakers_from_transcript_content("") == set()
        assert extract_speakers_from_transcript_content(None) == set()

    def test_names_with_punctuation(self):
        """Handle names with punctuation correctly."""
        content = "Mary O'Brien: [00:10] Hello\nJean-Pierre Martin: [00:15] Hi there"
        speakers = extract_speakers_from_transcript_content(content)
        assert "Mary O'Brien" in speakers
        assert "Jean-Pierre Martin" in speakers

    def test_repeated_speakers(self):
        """Return unique speakers only."""
        content = """\
John Doe: [00:10] First message
Jane Smith: [00:15] Response
John Doe: [00:20] Follow up"""

        speakers = extract_speakers_from_transcript_content(content)
        assert len(speakers) == 2
        assert "John Doe" in speakers
        assert "Jane Smith" in speakers

    def test_malformed_lines(self):
        """Skip lines that don't match speaker format."""
        content = """\
Rahul Sharma: [00:10] Valid speaker
This is just text without a speaker marker
Another: no timestamp here
Priya Nair: [00:15] Another valid speaker"""

        speakers = extract_speakers_from_transcript_content(content)
        assert len(speakers) == 2
        assert "Rahul Sharma" in speakers
        assert "Priya Nair" in speakers

    def test_different_timestamp_formats(self):
        """Handle different timestamp formats."""
        content = """\
Alice: [00:05] Short timestamp
Bob: [01:30] Longer timestamp
Charlie: [12:45] Even longer"""

        speakers = extract_speakers_from_transcript_content(content)
        assert len(speakers) == 3


def test_segment_enrichment_exact_match():
    """Test segment enrichment with exact speaker matching."""
    segments = [
        {"id": 1, "speaker": "Rahul Sharma", "text": "First message"},
        {"id": 2, "speaker": "Priya Nair", "text": "Response"},
        {"id": 3, "speaker": "Unknown Speaker", "text": "No match"},
    ]

    official_speakers = {"Rahul Sharma", "Priya Nair"}

    # Simulate enrichment logic
    enriched_count = 0
    for segment in segments:
        old_name = segment.get("speaker", "").strip()
        for official in official_speakers:
            if old_name == official or old_name.lower() == official.lower():
                if old_name != official:
                    segment["speaker"] = official
                    enriched_count += 1
                break

    # Should match Rahul and Priya, but not Unknown Speaker
    assert enriched_count == 0  # All already exact or not present
    assert segments[0]["speaker"] == "Rahul Sharma"
    assert segments[1]["speaker"] == "Priya Nair"
    assert segments[2]["speaker"] == "Unknown Speaker"  # unchanged


def test_segment_enrichment_case_insensitive():
    """Test enrichment with case-insensitive matching."""
    segments = [
        {"id": 1, "speaker": "rahul sharma", "text": "Mixed case"},
        {"id": 2, "speaker": "PRIYA NAIR", "text": "All caps"},
    ]

    official_speakers = {"Rahul Sharma", "Priya Nair"}

    enriched_count = 0
    for segment in segments:
        old_name = segment.get("speaker", "").strip()
        for official in official_speakers:
            if old_name == official or old_name.lower() == official.lower():
                if old_name != official:
                    segment["speaker"] = official
                    enriched_count += 1
                break

    assert enriched_count == 2
    assert segments[0]["speaker"] == "Rahul Sharma"
    assert segments[1]["speaker"] == "Priya Nair"


def test_segment_enrichment_no_match():
    """When speaker not in official list, segment unchanged."""
    segments = [
        {"id": 1, "speaker": "Unknown Person", "text": "No match"},
        {"id": 2, "speaker": "", "text": "Empty speaker"},
    ]

    official_speakers = {"Rahul Sharma", "Priya Nair"}

    enriched_count = 0
    for segment in segments:
        old_name = segment.get("speaker", "").strip()
        if not old_name:
            continue
        for official in official_speakers:
            if old_name == official or old_name.lower() == official.lower():
                if old_name != official:
                    segment["speaker"] = official
                    enriched_count += 1
                break

    assert enriched_count == 0
    assert segments[0]["speaker"] == "Unknown Person"  # unchanged
    assert segments[1]["speaker"] == ""  # unchanged


class TestTimestampBasedMatching:
    """Test timestamp-based matching for generic "Speaker" segments."""

    def test_extract_speaker_turns_with_times(self):
        """Extract speaker turns with timestamps from transcript."""
        content = """\
Harshada Pohane: [00:10] Hello everyone
Dipali Biradar: [00:15] Hi Harshada
Harshada Pohane: [00:20] Let's start
Dipali Biradar: [00:25] Sounds good"""

        turns = extract_speaker_turns_with_times(content)
        assert len(turns) == 4
        assert turns[0] == ("Harshada Pohane", 10.0)
        assert turns[1] == ("Dipali Biradar", 15.0)
        assert turns[2] == ("Harshada Pohane", 20.0)
        assert turns[3] == ("Dipali Biradar", 25.0)

    def test_alternating_speakers_generic_names(self):
        """Replace alternating generic "Speaker" with real names by timestamp."""
        content = """\
Harshada Pohane: [00:10] Hello
Dipali Biradar: [00:15] Hi there
Harshada Pohane: [00:20] Next topic"""

        turns = extract_speaker_turns_with_times(content)

        # Segments with generic "Speaker" name and timestamps
        segments = [
            {"id": 1, "speaker": "Speaker", "start_time": 10.5, "text": "Hello"},
            {"id": 2, "speaker": "Speaker", "start_time": 15.5, "text": "Hi there"},
            {"id": 3, "speaker": "Speaker", "start_time": 20.5, "text": "Next topic"},
        ]

        # Simulate timestamp-based matching with closest speaker within 5s window
        enriched = 0
        for segment in segments:
            if segment["speaker"] == "Speaker" and turns:
                best_match = None
                best_lag = float('inf')
                for speaker_name, turn_time in turns:
                    lag = segment["start_time"] - turn_time
                    if 0 <= lag <= 5 and lag < best_lag:
                        best_match = speaker_name
                        best_lag = lag
                if best_match:
                    segment["speaker"] = best_match
                    enriched += 1

        assert enriched == 3
        assert segments[0]["speaker"] == "Harshada Pohane"
        assert segments[1]["speaker"] == "Dipali Biradar"
        assert segments[2]["speaker"] == "Harshada Pohane"

    def test_speaker_no_match_unmatched_segment(self):
        """Keep "Speaker" when timestamp doesn't match any turn."""
        content = """\
Harshada Pohane: [00:10] Hello
Dipali Biradar: [00:20] Hi"""

        turns = extract_speaker_turns_with_times(content)

        # Segment at time with no speaker turn nearby (too far: 35-20=15s > 5s window)
        segment = {
            "id": 1,
            "speaker": "Speaker",
            "start_time": 35.0,  # No speaker turn within 5s window
            "text": "Orphaned",
        }

        # Attempt timestamp matching with closest speaker within 5s window
        matched = False
        if segment["speaker"] == "Speaker" and turns:
            best_match = None
            best_lag = float('inf')
            for speaker_name, turn_time in turns:
                lag = segment["start_time"] - turn_time
                if 0 <= lag <= 5 and lag < best_lag:
                    best_match = speaker_name
                    best_lag = lag
            if best_match:
                segment["speaker"] = best_match
                matched = True

        assert not matched
        assert segment["speaker"] == "Speaker"  # Stays generic

    def test_empty_transcript_no_enrichment(self):
        """Empty transcript yields no turns, segments stay unchanged."""
        turns = extract_speaker_turns_with_times("")
        assert turns == []

        segment = {"id": 1, "speaker": "Speaker", "start_time": 10.0}
        # Without turns, no match possible
        if turns:
            for speaker_name, turn_time in turns:
                if turn_time <= segment["start_time"] < turn_time + 300:
                    segment["speaker"] = speaker_name
                    break

        assert segment["speaker"] == "Speaker"  # Unchanged


def test_multi_speaker_enrichment_5_speakers():
    """Test enrichment with 5 speakers — all get real names, none stay as generic 'Speaker'."""
    content = """\
Alice Johnson: [00:10] Hello everyone
Bob Smith: [00:15] Hi Alice
Carol Davis: [00:20] Welcome to the call
David Lee: [00:25] Glad to be here
Emma Wilson: [00:30] Let's get started"""

    turns = extract_speaker_turns_with_times(content)
    assert len(turns) == 5

    # Simulate 5 alternating generic "Speaker" segments from diarization
    segments = [
        {"id": 1, "speaker": "Speaker", "start_time": 10.5, "text": "Hello everyone"},
        {"id": 2, "speaker": "Speaker", "start_time": 15.5, "text": "Hi Alice"},
        {"id": 3, "speaker": "Speaker", "start_time": 20.5, "text": "Welcome to the call"},
        {"id": 4, "speaker": "Speaker", "start_time": 25.5, "text": "Glad to be here"},
        {"id": 5, "speaker": "Speaker", "start_time": 30.5, "text": "Let's get started"},
    ]

    # Apply enrichment logic: match all 5 speakers independently
    enriched = 0
    for segment in segments:
        if segment["speaker"] == "Speaker" and turns:
            best_match = None
            best_lag = float('inf')
            for speaker_name, turn_time in turns:
                lag = segment["start_time"] - turn_time
                if 0 <= lag <= 5 and lag < best_lag:
                    best_match = speaker_name
                    best_lag = lag
            if best_match:
                segment["speaker"] = best_match
                enriched += 1

    # CRITICAL: All 5 speakers must be enriched, not just the first one
    assert enriched == 5, f"Expected 5 enriched, got {enriched}"
    assert segments[0]["speaker"] == "Alice Johnson"
    assert segments[1]["speaker"] == "Bob Smith"
    assert segments[2]["speaker"] == "Carol Davis"
    assert segments[3]["speaker"] == "David Lee"
    assert segments[4]["speaker"] == "Emma Wilson"
    # CRITICAL: No segment should stay as generic "Speaker"
    for seg in segments:
        assert seg["speaker"] != "Speaker", f"Segment {seg['id']} stayed as generic 'Speaker'"


def test_timestamp_epoch_conversion_5_speakers():
    """Test enrichment with proper epoch timestamp conversion.

    Simulates real scenario:
    - Graph API provides relative times [MM:SS] (0-based from meeting start)
    - DB segments have epoch times (wall-clock seconds)
    - Enrichment must convert relative → epoch for matching
    """
    # Graph API transcript with relative timestamps
    content = """\
Alice: [00:05] Hello
Bob: [00:10] Response
Charlie: [00:15] Comment
Diana: [00:20] Feedback
Eve: [00:25] Follow up"""

    turns_relative = extract_speaker_turns_with_times(content)
    assert len(turns_relative) == 5

    # Meeting started at epoch 1600000000 (arbitrary but realistic)
    meeting_start_epoch = 1600000000.0

    # Convert to epoch times (as the enrichment does)
    turns_epoch = [
        (name, meeting_start_epoch + rel_time)
        for name, rel_time in turns_relative
    ]

    # DB segments have epoch times, with small latency from Graph turns
    segments = [
        {"id": 1, "speaker": "Speaker", "start_time": meeting_start_epoch + 5.5, "text": "Hello"},
        {"id": 2, "speaker": "Speaker", "start_time": meeting_start_epoch + 10.5, "text": "Response"},
        {"id": 3, "speaker": "Speaker", "start_time": meeting_start_epoch + 15.5, "text": "Comment"},
        {"id": 4, "speaker": "Speaker", "start_time": meeting_start_epoch + 20.5, "text": "Feedback"},
        {"id": 5, "speaker": "Speaker", "start_time": meeting_start_epoch + 25.5, "text": "Follow up"},
    ]

    # Apply enrichment with epoch timestamp matching (10s window)
    enriched = 0
    for segment in segments:
        if segment["speaker"] == "Speaker" and turns_epoch:
            best_match = None
            best_lag = float('inf')
            for speaker_name, turn_time in turns_epoch:
                lag = segment["start_time"] - turn_time
                if 0 <= lag <= 10 and lag < best_lag:
                    best_match = speaker_name
                    best_lag = lag
            if best_match:
                segment["speaker"] = best_match
                enriched += 1

    # All 5 must be enriched with proper epoch timestamps
    assert enriched == 5
    assert segments[0]["speaker"] == "Alice"
    assert segments[1]["speaker"] == "Bob"
    assert segments[2]["speaker"] == "Charlie"
    assert segments[3]["speaker"] == "Diana"
    assert segments[4]["speaker"] == "Eve"


def test_multi_speaker_with_repeating_pattern():
    """Test alternating speakers (A-B-A-B pattern) with 2 speakers across many turns."""
    content = """\
Alice: [00:05] Point one
Bob: [00:10] My response
Alice: [00:15] Follow-up
Bob: [00:20] Agreement
Alice: [00:25] Final thought"""

    turns = extract_speaker_turns_with_times(content)
    assert len(turns) == 5

    # 5 diarized segments as generic "Speaker"
    segments = [
        {"id": 1, "speaker": "Speaker", "start_time": 5.5},
        {"id": 2, "speaker": "Speaker", "start_time": 10.5},
        {"id": 3, "speaker": "Speaker", "start_time": 15.5},
        {"id": 4, "speaker": "Speaker", "start_time": 20.5},
        {"id": 5, "speaker": "Speaker", "start_time": 25.5},
    ]

    enriched = 0
    for segment in segments:
        if segment["speaker"] == "Speaker" and turns:
            best_match = None
            best_lag = float('inf')
            for speaker_name, turn_time in turns:
                lag = segment["start_time"] - turn_time
                if 0 <= lag <= 5 and lag < best_lag:
                    best_match = speaker_name
                    best_lag = lag
            if best_match:
                segment["speaker"] = best_match
                enriched += 1

    # All 5 must be enriched (alternating pattern doesn't reduce count)
    assert enriched == 5
    assert segments[0]["speaker"] == "Alice"
    assert segments[1]["speaker"] == "Bob"
    assert segments[2]["speaker"] == "Alice"
    assert segments[3]["speaker"] == "Bob"
    assert segments[4]["speaker"] == "Alice"
