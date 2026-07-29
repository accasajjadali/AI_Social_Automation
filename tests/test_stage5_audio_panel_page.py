import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication
from app.application.audio_panel import AudioPanelController
from app.application.composition import ProjectSession
from app.application.timeline_editor import TimelineEditorController
from app.database.models import MediaAsset
from app.domain.editing import Clip, MediaReference, Project, Timeline, Track, TrackType
from app.domain.editing.audio import AudioPlan
from app.gui.audio_panel import AudioPanelPage
def test_audio_page_renders_injected_controller_state_without_repository_creation():
 app=QApplication.instance() or QApplication([]);clip=Clip(MediaReference(MediaAsset(id="a",workspace_id="w",filename="a.mp4")),0,0,1,"clip");project=Project("P",Timeline(24,1,(Track("A",TrackType.AUDIO,(clip,),"track"),)),"p")
 class Repo:
  def load_audio_plan(self,id):return AudioPlan(2.0,True)
 timeline=TimelineEditorController(ProjectSession(project));timeline.select_clip("clip");page=AudioPanelPage(AudioPanelController(timeline,Repo()))
 assert "a.mp4" in page.details.text() and "Muted: True" in page.details.text();page.close()
