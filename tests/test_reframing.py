import pytest
from app.application.reframing import Crop,ReframeService,ReframeUnavailable
def test_manual_fallback_and_unavailable_status():
 service=ReframeService();assert service.manual(Crop(0,0,.5,.5)).mode=='manual'
 with pytest.raises(ReframeUnavailable,match='not available'):service.face_focused('source')
def test_injected_detector_is_truthful():
 class Detector:
  def detect(self,_):return Crop(.1,.1,.5,.5)
 assert ReframeService(Detector()).face_focused('source').mode=='detected'
