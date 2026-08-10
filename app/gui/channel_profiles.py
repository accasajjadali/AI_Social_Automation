from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QPushButton,QTableWidget,QTableWidgetItem,QLineEdit,QComboBox,QHBoxLayout,QMessageBox
from app.application.channel_profiles import ChannelProfile,ChannelPlatform
class ChannelProfilesPage(QWidget):
 def __init__(self,controller):
  super().__init__(); self.controller=controller; layout=QVBoxLayout(self); layout.addWidget(QLabel("Channel Profiles")); self.name=QLineEdit(); self.platform=QComboBox(); self.platform.addItems([p.value for p in ChannelPlatform]); layout.addWidget(self.name); layout.addWidget(self.platform); buttons=QHBoxLayout(); self.save_button=QPushButton("Save"); self.duplicate_button=QPushButton("Duplicate"); self.default_button=QPushButton("Set Default"); self.delete_button=QPushButton("Delete"); self.refresh_button=QPushButton("Refresh")
  for b in (self.save_button,self.duplicate_button,self.default_button,self.delete_button,self.refresh_button):buttons.addWidget(b)
  layout.addLayout(buttons); self.table=QTableWidget(0,3); self.table.setHorizontalHeaderLabels(("Name","Platform","Default")); layout.addWidget(self.table)
  self.refresh_button.clicked.connect(self.refresh); self.save_button.clicked.connect(self.save); self.duplicate_button.clicked.connect(self.duplicate); self.default_button.clicked.connect(self.set_default); self.delete_button.clicked.connect(self.delete); self.refresh()
 def selected(self):
  row=self.table.currentRow(); state=self.controller.refresh(); return state.profiles[row] if 0<=row<len(state.profiles) else None
 def refresh(self):
  state=self.controller.refresh(); default=self.controller.service.get_default(); self.table.setRowCount(len(state.profiles))
  for i,p in enumerate(state.profiles):
   for j,v in enumerate((p.name,p.platform.value,"Yes" if default and default.id==p.id else "")):self.table.setItem(i,j,QTableWidgetItem(v))
 def save(self):
  try:self.controller.save(ChannelProfile(name=self.name.text(),platform=self.platform.currentText())); self.refresh()
  except Exception as e: QMessageBox.warning(self,"Channel Profiles","Profile could not be saved. Check the entered values.")
 def duplicate(self):
  if p:=self.selected(): self.controller.duplicate(p.id); self.refresh()
 def set_default(self):
  if p:=self.selected(): self.controller.set_default(p.id); self.refresh()
 def delete(self):
  if p:=self.selected() and QMessageBox.question(self,"Delete profile","Delete this profile?",QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:self.controller.delete(p.id); self.refresh()
