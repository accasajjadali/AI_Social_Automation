import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from app.application.composition import ProjectSession
from app.application.subtitle_panel import SubtitlePanelController
from app.domain.editing import Project, Timeline, Track, TrackType
from app.domain.editing.subtitles import SubtitleCue, SubtitleTrack
from app.gui.subtitle_panel import SubtitlePanelPage

class Repository:
    def __init__(self): self.cues=SubtitleTrack((SubtitleCue("1/3","2/3","First"),))
    def load_subtitles(self, track):return self.cues
    def save_subtitles(self,track,cues):self.cues=cues
def test_subtitle_page_renders_injected_state_and_import_provider_once(tmp_path):
    app=QApplication.instance() or QApplication([]);repo=Repository();project=Project("Film",Timeline(24,0,(Track("Sub",TrackType.SUBTITLE,(),"subtitle"),)),"p");calls=[];changed=[]
    source=tmp_path/"input.srt";source.write_text("1\n00:00:01,000 --> 00:00:02,000\nUpdated\n",encoding="utf-8")
    page=SubtitlePanelPage(SubtitlePanelController(ProjectSession(project),repo),import_provider=lambda:calls.append(1) or source,on_changed=lambda:changed.append(1))
    assert page.list.count()==1 and "1/3" in page.list.item(0).text()
    page.import_srt();assert calls==[1] and changed==[1] and "Updated" in page.list.item(0).text();page.close()

def test_subtitle_page_switches_projects_without_stale_cues_or_selection():
    app=QApplication.instance() or QApplication([]);repo=Repository();session=ProjectSession()
    page=SubtitlePanelPage(SubtitlePanelController(session,repo));assert page.list.count()==0 and not page.export_button.isEnabled()
    session.current_project=Project("One",Timeline(24,0,(Track("Sub",TrackType.SUBTITLE,(),"subtitle"),)),"one");page.refresh();page.list.setCurrentRow(0)
    assert page.list.count()==1
    session.current_project=Project("Two",Timeline(24,0),"two");page.refresh()
    assert page.list.count()==0 and "No subtitle track" in page.empty.text() and not page.previous_button.isEnabled();page.close()
