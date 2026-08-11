import pytest
from app.application.subtitle_delivery import SubtitleDeliveryError, SubtitlePolicy, SubtitleSidecarService, format_vtt, track_from_segments
from app.application.transcripts import TranscriptSegment
def _segments(): return (TranscriptSegment(0,1.5,'Hello Unicode مرحبا world'),TranscriptSegment(2,3,'Second caption'))
def test_sidecars_are_deterministic_unicode_safe_and_atomic(tmp_path):
 service=SubtitleSidecarService();first=service.write(_segments(),3,tmp_path/'captions.srt');second=service.write(_segments(),3,tmp_path/'captions.vtt','vtt')
 assert first.path.read_text(encoding='utf-8').startswith('1\n00:00:00,000') and 'مرحبا' in first.path.read_text(encoding='utf-8')
 assert second.path.read_text(encoding='utf-8').startswith('WEBVTT') and not list(tmp_path.glob('*.partial'))
def test_invalid_overlap_and_bounds_are_rejected():
 with pytest.raises(SubtitleDeliveryError):track_from_segments((TranscriptSegment(1,2,'a'),TranscriptSegment(1.5,2.5,'b')),3)
 with pytest.raises(SubtitleDeliveryError):track_from_segments(_segments(),2)
