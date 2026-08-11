"""Deterministic, accessible sidecar subtitle delivery for reviewed transcripts."""
from __future__ import annotations
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from app.application.transcripts import TranscriptSegment
from app.domain.editing.subtitles import SubtitleCue, SubtitleError, SubtitleStyle, SubtitleTrack, format_srt
from app.domain.editing.time import TimeValue
from app.domain.editing.ffmpeg import FFmpegCommand

class SubtitleDeliveryError(ValueError): pass
@dataclass(frozen=True)
class SubtitlePolicy:
 version:str='fp08-v1'; max_line_length:int=42; max_lines:int=2; safe_margin_percent:int=8
 def __post_init__(self):
  if self.max_line_length<12 or self.max_lines<1 or not 0<=self.safe_margin_percent<25:raise SubtitleDeliveryError('Invalid subtitle accessibility policy.')
@dataclass(frozen=True)
class SubtitleArtifact:
 id:str; path:Path; content_hash:str; format:str; state:str='completed'; warnings:tuple[str,...]=()
def _wrap(text,limit,lines):
 words=' '.join(text.replace('\r\n','\n').replace('\r','\n').split()).split(); result=[]; current=''
 for word in words:
  next_word=f'{current} {word}'.strip()
  if len(next_word)>limit and current: result.append(current);current=word
  else: current=next_word
 if current:result.append(current)
 if len(result)>lines: return '\n'.join(result[:lines-1]+[' '.join(result[lines-1:])[:limit-1]+'…'])
 return '\n'.join(result)
def track_from_segments(segments,source_duration,policy=SubtitlePolicy(),language='und'):
 cues=[]; prior=TimeValue(0)
 for segment in segments:
  start,end=TimeValue(str(segment.start_seconds)),TimeValue(str(segment.end_seconds))
  if start<prior or end>TimeValue(str(source_duration)) or end<=start:raise SubtitleDeliveryError('Transcript timings are invalid for this source.')
  cues.append(SubtitleCue(start,end,_wrap(segment.text,policy.max_line_length,policy.max_lines)));prior=end
 return SubtitleTrack(tuple(cues),SubtitleStyle(font_size=42,color='white'))
def format_vtt(track):
 def stamp(value): return format_srt(SubtitleTrack((SubtitleCue(value,value+TimeValue('0.001'),'x'),))).splitlines()[1].split(' --> ')[0].replace(',', '.')
 return 'WEBVTT\n\n'+'\n\n'.join(f'{stamp(cue.start)} --> {stamp(cue.end)}\n{cue.text}' for cue in track.cues)+'\n'
class SubtitleSidecarService:
 def write(self,segments,source_duration,destination,format='srt',policy=SubtitlePolicy()):
  if format not in {'srt','vtt'}:raise SubtitleDeliveryError('Unsupported subtitle format.')
  track=track_from_segments(segments,source_duration,policy);content=format_srt(track) if format=='srt' else format_vtt(track)
  target=Path(destination);target.parent.mkdir(parents=True,exist_ok=True);temporary=target.with_suffix(target.suffix+'.partial')
  temporary.write_text(content,encoding='utf-8',newline='\n');temporary.replace(target)
  return SubtitleArtifact(sha256(f'{policy.version}|{content}'.encode()).hexdigest()[:32],target,sha256(content.encode()).hexdigest(),format)
def escape_ffmpeg_subtitle_path(path):
 return str(Path(path)).replace('\\','/').replace(':','\\:').replace("'","\\'")
def build_burnin_command(ffmpeg,source,sidecar,destination,width=1080,height=1920):
 style="FontName=Arial,FontSize=42,PrimaryColour=&H00FFFFFF,OutlineColour=&H80000000,BorderStyle=1,Outline=2,MarginV=150"
 filter_value=f"subtitles='{escape_ffmpeg_subtitle_path(sidecar)}':force_style='{style}'"
 return FFmpegCommand((ffmpeg,'-n','-i',str(source),'-vf',filter_value,'-s',f'{width}x{height}','-c:v','libx264','-c:a','aac',str(destination)),Path(destination),False)
