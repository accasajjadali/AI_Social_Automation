from dataclasses import FrozenInstanceError
import pytest
from app.media.probes import *
from app.media.files import MediaFileNotFoundError, MediaFileTypeError
from app.media.probes import _parse_optional_string, _parse_positive_integer
from app.media.probes import _parse_non_negative_float, _parse_frame_rate
from app.media.probes import _normalise_streams, _normalise_format
from app.media.probes import _select_video_stream, _select_audio_stream
from app.media.probes import _is_metadata_complete
from types import SimpleNamespace
import subprocess

def test_probe_contracts_are_immutable():
    metadata=MediaMetadata();result=MediaProbeResult(metadata,"filesystem",("warning",),False)
    assert all(getattr(metadata,name) is None for name in metadata.__dataclass_fields__)
    with pytest.raises(FrozenInstanceError): metadata.width=1
    with pytest.raises(FrozenInstanceError): result.probe_mode="ffprobe"
    assert isinstance(result.warnings,tuple)
def test_filesystem_probe_is_read_only(tmp_path):
    path=tmp_path/'empty.mp4';path.write_bytes(b'');before=path.read_bytes();result=FilesystemMetadataProbe().probe(path)
    assert result.probe_mode=="filesystem" and result.warnings and not result.metadata_complete and result.metadata==MediaMetadata() and path.read_bytes()==before
def test_filesystem_probe_uses_phase_three_validation(tmp_path):
    probe=FilesystemMetadataProbe()
    with pytest.raises(MediaFileNotFoundError): probe.probe(tmp_path/'missing')
    with pytest.raises(MediaFileTypeError): probe.probe(tmp_path)
def test_probe_exception_hierarchy_and_protocol_import():
    assert issubclass(ProbeExecutableNotFoundError,MediaProbeError) and issubclass(ProbeTimeoutError,MediaProbeError) and isinstance(FilesystemMetadataProbe(),MediaMetadataProbe)
def test_ffprobe_shell_is_safe_and_mocked(tmp_path,monkeypatch):
    path=tmp_path/'x.mp4';path.write_bytes(b'x');calls=[]
    monkeypatch.setattr('app.media.probes.subprocess.run',lambda args,**kw:(calls.append((args,kw)) or SimpleNamespace(returncode=0,stdout='{}',stderr='')))
    result=FFprobeMetadataProbe('fake',2).probe(path)
    assert result.probe_mode=='ffprobe' and result.metadata==MediaMetadata() and isinstance(calls[0][0],list) and calls[0][0][-1]==str(path) and calls[0][1]=={'shell':False,'capture_output':True,'text':True,'timeout':2.0,'check':False}
def test_ffprobe_shell_errors(tmp_path,monkeypatch):
    path=tmp_path/'x.mp4';path.write_bytes(b'x')
    monkeypatch.setattr('app.media.probes.shutil.which',lambda _:None)
    with pytest.raises(ProbeExecutableNotFoundError):FFprobeMetadataProbe().probe(path)
    with pytest.raises(ValueError):FFprobeMetadataProbe(timeout_seconds=0)
@pytest.mark.parametrize('value,expected',[(' text ','text'),('',None),(' ',None),(None,None),(1,None),(1.0,None),(True,None),([],None),({},None)])
def test_optional_string_parser(value,expected): assert _parse_optional_string(value)==expected
@pytest.mark.parametrize('value,expected',[(1,1),(' 42 ',42),(0,None),('0',None),(-1,None),('-1',None),('1.0',None),('1e2',None),('0x10',None),('',None),(None,None),(True,None),(1.0,None),(float('nan'),None),([],None),({},None)])
def test_positive_integer_parser(value,expected): assert _parse_positive_integer(value)==expected
@pytest.mark.parametrize('value,expected',[(1,1.0),(1.5,1.5),(' 2.5 ',2.5),(0,0.0),('0',0.0),(-1,None),('NaN',None),(float('inf'),None),(True,None),([],None)])
def test_duration_parser(value,expected): assert _parse_non_negative_float(value)==expected
@pytest.mark.parametrize('value,expected',[('30000/1001',30000/1001),('25/1',25.0),(' 29.97 ',29.97),(' 25 / 1 ',25.0),(30,30.0),(0,None),('1/0',None),('0/1',None),('bad',None),('1/2/3',None),(True,None),('NaN',None),([],None)])
def test_frame_rate_parser(value,expected):
 result=_parse_frame_rate(value)
 assert result==pytest.approx(expected) if expected is not None else result is None
def test_stream_normalisation_is_ordered_identity_safe():
 a={"codec_type":"video"};b={"codec_type":"audio"};streams=[a,None,"bad",b,a]
 result=_normalise_streams({"streams":streams})
 assert isinstance(result,tuple) and result==(a,b,a) and result[0] is a and streams==[a,None,"bad",b,a]
@pytest.mark.parametrize('value',[None,[],"x",(),{},1,1.0,True])
def test_stream_normalisation_invalid_values(value): assert _normalise_streams({"streams":value})==()
def test_format_normalisation_is_identity_safe():
 format_data={"format_name":"mp4"};root={"format":format_data};assert _normalise_format(root) is format_data and root["format"]==format_data
@pytest.mark.parametrize('value',[None,"x",[],(),1,1.0,True])
def test_format_normalisation_invalid_values(value):
 first=_normalise_format({"format":value});second=_normalise_format({"format":value});assert first=={} and first is not second
def test_stream_selection_is_exact_ordered_and_identity_safe():
 video_one={"codec_type":"video","index":1};video_two={"codec_type":"video","index":2};audio={"codec_type":"audio"};streams=[None,{"codec_type":"Video"},audio,video_one,video_two]
 assert _select_video_stream(streams) is video_one and _select_audio_stream(streams) is audio and streams[3] is video_one
@pytest.mark.parametrize('value',[None,{}, {"codec_type":"Video"},{"codec_type":" video "},{"codec_type":"subtitle"},{"codec_type":1},{"width":10},"bad"])
def test_video_selection_ignores_non_exact_or_malformed(value): assert _select_video_stream([value]) is None
@pytest.mark.parametrize('value',[None,{}, {"codec_type":"Audio"},{"codec_type":" audio "},{"codec_type":"data"},{"codec_type":1},{"channels":2},"bad"])
def test_audio_selection_ignores_non_exact_or_malformed(value): assert _select_audio_stream([value]) is None
def test_ffprobe_direct_metadata_mapping(tmp_path,monkeypatch):
 path=tmp_path/'x.mp4';path.write_bytes(b'x')
 payload={'streams':[{'codec_type':'video','width':'1920','height':'1080','codec_name':' h264 '},{'codec_type':'audio','codec_name':' aac ','sample_rate':'48000','channels':'2'}],'format':{'format_name':' mp4 '}}
 monkeypatch.setattr('app.media.probes.subprocess.run',lambda *a,**k:SimpleNamespace(returncode=0,stdout=json.dumps(payload),stderr=''))
 result=FFprobeMetadataProbe('fake').probe(path);m=result.metadata
 assert (m.width,m.height,m.video_codec,m.audio_codec,m.audio_sample_rate,m.audio_channels,m.format_name)==(1920,1080,'h264','aac',48000,2,'mp4') and m.duration_seconds is None and m.frame_rate is None and m.bit_rate is None and not result.metadata_complete
def test_ffprobe_direct_mapping_first_stream_and_invalid_values(tmp_path,monkeypatch):
 path=tmp_path/'x.mp4';path.write_bytes(b'x');payload={'streams':[{'codec_type':'video','width':'0'},{'codec_type':'video','width':'99'},{'codec_type':'audio','channels':True}],'format':{'format_name':' '}}
 monkeypatch.setattr('app.media.probes.subprocess.run',lambda *a,**k:SimpleNamespace(returncode=0,stdout=json.dumps(payload),stderr=''))
 m=FFprobeMetadataProbe('fake').probe(path).metadata;assert m.width is None and m.height is None and m.audio_channels is None and m.format_name is None
@pytest.mark.parametrize('format_duration,video_duration,audio_duration,expected',[("12.5","8","4",12.5),(None,"8.75","4",8.75),('bad','bad','4.25',4.25),(0,'8','4',0.0),(None,0,'4',0.0),(None,None,'0',0.0),(None,None,None,None)])
def test_ffprobe_duration_fallback(tmp_path,monkeypatch,format_duration,video_duration,audio_duration,expected):
 path=tmp_path/'x.mp4';path.write_bytes(b'x');payload={'streams':[{'codec_type':'video','duration':video_duration},{'codec_type':'audio','duration':audio_duration}],'format':{'duration':format_duration}}
 monkeypatch.setattr('app.media.probes.subprocess.run',lambda *a,**k:SimpleNamespace(returncode=0,stdout=json.dumps(payload),stderr=''))
 result=FFprobeMetadataProbe('fake').probe(path);assert result.metadata.duration_seconds==expected and result.metadata.frame_rate is None and result.metadata.bit_rate is None and not result.metadata_complete
@pytest.mark.parametrize('format_rate,video_rate,audio_rate,expected',[("128000","900000","192000",128000),(None,"900000","192000",900000),('bad','bad','192000',192000),(None,None,None,None)])
def test_ffprobe_bit_rate_fallback(tmp_path,monkeypatch,format_rate,video_rate,audio_rate,expected):
 path=tmp_path/'x.mp4';path.write_bytes(b'x');payload={'streams':[{'codec_type':'video','bit_rate':video_rate},{'codec_type':'audio','bit_rate':audio_rate}],'format':{'bit_rate':format_rate}}
 monkeypatch.setattr('app.media.probes.subprocess.run',lambda *a,**k:SimpleNamespace(returncode=0,stdout=json.dumps(payload),stderr=''))
 result=FFprobeMetadataProbe('fake').probe(path);assert result.metadata.bit_rate==expected and result.metadata.frame_rate is None and not result.metadata_complete
@pytest.mark.parametrize('avg,r,expected',[("30000/1001","30/1",30000/1001),(24,"60/1",24.0),(None,"25/1",25.0),('bad',29.97,29.97),('0/0','25/1',25.0),(None,None,None)])
def test_ffprobe_frame_rate_fallback(tmp_path,monkeypatch,avg,r,expected):
 path=tmp_path/'x.mp4';path.write_bytes(b'x');payload={'streams':[{'codec_type':'video','avg_frame_rate':avg,'r_frame_rate':r}],'format':{}}
 monkeypatch.setattr('app.media.probes.subprocess.run',lambda *a,**k:SimpleNamespace(returncode=0,stdout=json.dumps(payload),stderr=''))
 result=FFprobeMetadataProbe('fake').probe(path);assert result.metadata.frame_rate==pytest.approx(expected) if expected is not None else result.metadata.frame_rate is None
def test_ffprobe_frame_rate_uses_first_video_only(tmp_path,monkeypatch):
 path=tmp_path/'x.mp4';path.write_bytes(b'x');payload={'streams':[{'codec_type':'video','avg_frame_rate':'bad'},{'codec_type':'video','avg_frame_rate':'60/1'}],'format':{}}
 monkeypatch.setattr('app.media.probes.subprocess.run',lambda *a,**k:SimpleNamespace(returncode=0,stdout=json.dumps(payload),stderr=''))
 assert FFprobeMetadataProbe('fake').probe(path).metadata.frame_rate is None
def test_metadata_completeness_profiles_and_core_fields():
 video=MediaMetadata(duration_seconds=0.0,format_name='mp4',bit_rate=1,width=1,height=1,video_codec='h264',frame_rate=24)
 audio=MediaMetadata(duration_seconds=1,format_name='mp3',bit_rate=1,audio_codec='aac',audio_sample_rate=48000,audio_channels=2)
 assert _is_metadata_complete(video) and _is_metadata_complete(audio)
 assert not _is_metadata_complete(MediaMetadata(width=1,height=1,video_codec='h264',frame_rate=24))
 assert not _is_metadata_complete(MediaMetadata(duration_seconds=1,format_name='mp4',bit_rate=1,width=1,height=1,audio_codec='aac',audio_channels=2))
def test_ffprobe_completeness_integration(tmp_path,monkeypatch):
 path=tmp_path/'x.mp4';path.write_bytes(b'x');payload={'streams':[{'codec_type':'video','width':1,'height':1,'codec_name':'h264','avg_frame_rate':'24'}],'format':{'duration':'1','bit_rate':'100','format_name':'mp4'}}
 monkeypatch.setattr('app.media.probes.subprocess.run',lambda *a,**k:SimpleNamespace(returncode=0,stdout=json.dumps(payload),stderr=''))
 assert FFprobeMetadataProbe('fake').probe(path).metadata_complete
class _RecordingProbe:
 def __init__(self,result,events=None,name=None): self.result=result;self.calls=[];self.events=events;self.name=name
 def probe(self,path):
  self.calls.append(path)
  if self.events is not None:self.events.append(self.name)
  return self.result

def _probe_result(metadata=None,warnings=(),complete=False):
 return MediaProbeResult(metadata or MediaMetadata(),"child",warnings,complete)

def test_fallback_probe_constructor_contract():
 class Probe:
  def probe(self,path): return _probe_result()
 probe=Probe();source=[probe];fallback=FallbackMediaMetadataProbe(source)
 source.clear();assert fallback.probes==(probe,) and isinstance(fallback,MediaMetadataProbe)
 assert fallback.probe('not accessed').probe_mode == 'fallback'
@pytest.mark.parametrize('value,exc',[([],ValueError),(None,TypeError),('x',TypeError),([object()],TypeError)])
def test_fallback_probe_invalid_constructor(value,exc):
 with pytest.raises(exc):FallbackMediaMetadataProbe(value)

def test_fallback_executes_each_child_once_in_order_and_keeps_probes_immutable():
 events=[]; first=_RecordingProbe(_probe_result(),events,'one'); second=_RecordingProbe(_probe_result(),events,'two')
 fallback=FallbackMediaMetadataProbe([first,second]); stored=fallback.probes
 fallback.probe('source.mp4')
 assert events==['one','two'] and first.calls==['source.mp4'] and second.calls==['source.mp4'] and fallback.probes is stored

def test_fallback_forwards_the_exact_source_object_to_every_child():
 source=Path('exact-source.mp4'); first=_RecordingProbe(_probe_result()); second=_RecordingProbe(_probe_result())
 FallbackMediaMetadataProbe([first,second]).probe(source)
 assert first.calls[0] is source and second.calls[0] is source

def test_fallback_invokes_repeated_probe_for_each_configured_occurrence():
 probe=_RecordingProbe(_probe_result())
 FallbackMediaMetadataProbe([probe,probe]).probe('source')
 assert probe.calls==['source','source']

def test_fallback_does_not_stop_for_complete_or_early_complete_merge():
 first=_RecordingProbe(_probe_result(MediaMetadata(width=1),complete=True)); second=_RecordingProbe(_probe_result(MediaMetadata(height=1)))
 third=_RecordingProbe(_probe_result(MediaMetadata(duration_seconds=1,format_name='mp4',bit_rate=1,video_codec='h264',frame_rate=24)))
 FallbackMediaMetadataProbe([first,second,third]).probe('source')
 assert len(first.calls)==len(second.calls)==len(third.calls)==1

@pytest.mark.parametrize('field,first,later',[
 ('width',1920,1280),('height',1080,720),('duration_seconds',0.0,20.0),('frame_rate',24.0,30.0),('bit_rate',100,200),
 ('video_codec','h264','hevc'),('audio_codec','aac','opus'),('audio_sample_rate',48000,44100),('audio_channels',2,1),('format_name','mp4','mov'),
])
def test_fallback_merges_each_field_first_non_none(field,first,later):
 result=FallbackMediaMetadataProbe([_RecordingProbe(_probe_result(MediaMetadata(**{field:first}))),_RecordingProbe(_probe_result(MediaMetadata(**{field:later}))) ]).probe('source')
 assert getattr(result.metadata,field)==first

@pytest.mark.parametrize('field,value',[
 ('width',1920),('height',1080),('duration_seconds',1.0),('frame_rate',24.0),('bit_rate',100),
 ('video_codec','h264'),('audio_codec','aac'),('audio_sample_rate',48000),('audio_channels',2),('format_name','mp4'),
])
def test_fallback_merges_later_value_when_first_is_none_and_preserves_all_none(field,value):
 fallback=FallbackMediaMetadataProbe([_RecordingProbe(_probe_result()),_RecordingProbe(_probe_result(MediaMetadata(**{field:value})))])
 assert getattr(fallback.probe('source').metadata,field)==value
 assert getattr(FallbackMediaMetadataProbe([_RecordingProbe(_probe_result()),_RecordingProbe(_probe_result())]).probe('source').metadata,field) is None

@pytest.mark.parametrize('field,value',[('duration_seconds',0.0),('duration_seconds',0),('bit_rate',0),('width',0),('format_name','')])
def test_fallback_preserves_falsey_non_none_values(field,value):
 result=FallbackMediaMetadataProbe([_RecordingProbe(_probe_result(MediaMetadata(**{field:value}))),_RecordingProbe(_probe_result(MediaMetadata(**{field:'later'}))) ]).probe('source')
 assert getattr(result.metadata,field)==value

def test_fallback_merges_fields_independently_and_does_not_overwrite_earlier_values():
 first=MediaMetadata(width=1920,height=1080,video_codec='h264',duration_seconds=2)
 second=MediaMetadata(width=1280,format_name='mov,mp4',audio_codec='aac',audio_sample_rate=48000,audio_channels=2,bit_rate=100)
 third=MediaMetadata(frame_rate=24)
 result=FallbackMediaMetadataProbe([_RecordingProbe(_probe_result(first)),_RecordingProbe(_probe_result(second)),_RecordingProbe(_probe_result(third))]).probe('source')
 assert result.metadata==MediaMetadata(width=1920,height=1080,video_codec='h264',duration_seconds=2,format_name='mov,mp4',audio_codec='aac',audio_sample_rate=48000,audio_channels=2,bit_rate=100,frame_rate=24)
 assert result.metadata_complete

def test_fallback_recomputes_completeness_from_merged_metadata_only():
 partial=_RecordingProbe(_probe_result(MediaMetadata(duration_seconds=0,format_name='mp4',bit_rate=1,width=1),complete=True))
 remaining=_RecordingProbe(_probe_result(MediaMetadata(height=1,video_codec='h264',frame_rate=24),complete=False))
 assert FallbackMediaMetadataProbe([partial,remaining]).probe('source').metadata_complete
 assert not FallbackMediaMetadataProbe([_RecordingProbe(_probe_result(MediaMetadata(width=1),complete=True))]).probe('source').metadata_complete

def test_fallback_merges_warnings_in_order_without_deduplication_or_mutation():
 first_warnings=('a','b'); second_warnings=('b','c')
 result=FallbackMediaMetadataProbe([_RecordingProbe(_probe_result(warnings=first_warnings)),_RecordingProbe(_probe_result(warnings=second_warnings))]).probe('source')
 assert result.warnings==('a','b','b','c') and isinstance(result.warnings,tuple) and first_warnings==('a','b') and second_warnings==('b','c')

def test_fallback_creates_new_result_and_metadata_with_fallback_mode():
 child_result=_probe_result(MediaMetadata(width=1),('warning',),True)
 result=FallbackMediaMetadataProbe([_RecordingProbe(child_result)]).probe('source')
 assert isinstance(result,MediaProbeResult) and isinstance(result.metadata,MediaMetadata) and result.probe_mode=='fallback'
 assert result is not child_result and result.metadata is not child_result.metadata

class _FailingProbe:
 def __init__(self,error,events=None,name=None): self.error=error;self.calls=[];self.events=events;self.name=name
 def probe(self,path):
  self.calls.append(path)
  if self.events is not None:self.events.append(self.name)
  raise self.error

def test_fallback_recovers_from_first_failure_and_runs_later_child_with_exact_source():
 source=Path('source.mp4'); first=_FailingProbe(ValueError('broken')); second=_RecordingProbe(_probe_result(MediaMetadata(width=1),('success',)))
 result=FallbackMediaMetadataProbe([first,second]).probe(source)
 assert first.calls[0] is source and second.calls[0] is source and result.metadata.width==1
 assert result.warnings==('_FailingProbe failed: ValueError: broken','success')

def test_fallback_recovers_from_middle_and_final_failures_in_execution_order():
 events=[]; first=_RecordingProbe(_probe_result(MediaMetadata(width=1),('one-a','one-b')),events,'one')
 middle=_FailingProbe(RuntimeError('middle'),events,'two'); final=_FailingProbe(ValueError('final'),events,'three')
 result=FallbackMediaMetadataProbe([first,middle,final]).probe('source')
 assert events==['one','two','three'] and result.metadata.width==1
 assert result.warnings==('one-a','one-b','_FailingProbe failed: RuntimeError: middle','_FailingProbe failed: ValueError: final')

@pytest.mark.parametrize('error,expected',[
 (ValueError('broken'),'_FailingProbe failed: ValueError: broken'),
 (RuntimeError('gone'),'_FailingProbe failed: RuntimeError: gone'),
 (ValueError(),'_FailingProbe failed: ValueError'),
])
def test_fallback_failure_warning_is_deterministic_and_safe(error,expected):
 result=FallbackMediaMetadataProbe([_FailingProbe(error),_RecordingProbe(_probe_result())]).probe('ignored-source.mp4')
 assert result.warnings==(expected,) and 'Traceback' not in result.warnings[0] and 'ignored-source.mp4' not in result.warnings[0]

def test_fallback_preserves_duplicate_success_and_failure_warnings_without_mutation():
 child_warnings=('duplicate','duplicate'); result=FallbackMediaMetadataProbe([
  _RecordingProbe(_probe_result(warnings=child_warnings)),_FailingProbe(ValueError('same')),_FailingProbe(ValueError('same'))
 ]).probe('source')
 assert result.warnings==('duplicate','duplicate','_FailingProbe failed: ValueError: same','_FailingProbe failed: ValueError: same')
 assert isinstance(result.warnings,tuple) and child_warnings==('duplicate','duplicate')

def test_fallback_raises_deterministic_error_after_all_children_fail():
 first_error=ValueError('first'); last_error=RuntimeError('second'); first=_FailingProbe(first_error); second=_FailingProbe(last_error)
 with pytest.raises(FallbackMediaProbeError) as caught: FallbackMediaMetadataProbe([first,second]).probe('source')
 assert caught.value.__cause__ is last_error
 assert str(caught.value)=='All metadata probes failed: _FailingProbe failed: ValueError: first; _FailingProbe failed: RuntimeError: second'
 assert len(first.calls)==len(second.calls)==1

def test_fallback_counts_empty_success_as_success_and_recomputes_completeness():
 result=FallbackMediaMetadataProbe([_FailingProbe(ValueError('bad')),_RecordingProbe(_probe_result())]).probe('source')
 assert result.probe_mode=='fallback' and result.metadata==MediaMetadata() and not result.metadata_complete

def test_fallback_merges_successful_results_across_failure_gaps_without_overwriting():
 first=_RecordingProbe(_probe_result(MediaMetadata(width=1920,duration_seconds=0)))
 failed=_FailingProbe(RuntimeError('gap'))
 last=_RecordingProbe(_probe_result(MediaMetadata(width=1280,height=1080,video_codec='h264',frame_rate=24,format_name='mp4',bit_rate=1)))
 result=FallbackMediaMetadataProbe([first,failed,last]).probe('source')
 assert result.metadata.width==1920 and result.metadata.duration_seconds==0 and result.metadata.height==1080 and result.metadata_complete

@pytest.mark.parametrize('error',[KeyboardInterrupt(),SystemExit(),GeneratorExit()])
def test_fallback_does_not_catch_base_exceptions(error):
 later=_RecordingProbe(_probe_result())
 with pytest.raises(type(error)): FallbackMediaMetadataProbe([_FailingProbe(error),later]).probe('source')
 assert later.calls==[]

@pytest.mark.parametrize('bad_result',[None,1,object()])
def test_fallback_treats_malformed_child_result_as_failure_and_continues(bad_result):
 result=FallbackMediaMetadataProbe([_RecordingProbe(bad_result),_RecordingProbe(_probe_result(MediaMetadata(width=1))) ]).probe('source')
 assert result.metadata.width==1 and len(result.warnings)==1 and '_RecordingProbe failed: AttributeError:' in result.warnings[0]

def test_fallback_treats_missing_warnings_as_failure_and_raises_when_all_fail():
 class MissingWarnings:
  metadata=MediaMetadata()
 with pytest.raises(FallbackMediaProbeError) as caught: FallbackMediaMetadataProbe([_RecordingProbe(MissingWarnings())]).probe('source')
 assert 'AttributeError' in str(caught.value)

def test_fallback_does_not_mutate_children_or_stored_probes_when_failures_occur():
 result=_probe_result(MediaMetadata(width=1),('original',)); failure=ValueError('broken'); success=_RecordingProbe(result); failed=_FailingProbe(failure)
 fallback=FallbackMediaMetadataProbe([success,failed]); probes=fallback.probes
 final=fallback.probe('source')
 assert fallback.probes is probes and result.metadata.width==1 and result.warnings==('original',) and failure.args==('broken',)
 assert final is not result and final.metadata is not result.metadata

def test_fallback_realistic_ffprobe_then_filesystem_composition():
 ffprobe_like=_RecordingProbe(_probe_result(MediaMetadata(duration_seconds=3,format_name='mp4',bit_rate=10,width=1920,height=1080,video_codec='h264',frame_rate=30)))
 filesystem_like=_RecordingProbe(_probe_result(MediaMetadata(width=640,audio_codec='aac')))
 result=FallbackMediaMetadataProbe([ffprobe_like,filesystem_like]).probe('in-memory-source')
 assert result.probe_mode=='fallback' and result.metadata.width==1920 and result.metadata.audio_codec=='aac' and result.metadata_complete

def test_fallback_realistic_ffprobe_failure_then_filesystem_success():
 failure=_FailingProbe(ProbeExecutableNotFoundError('unavailable'))
 filesystem_like=_RecordingProbe(_probe_result(MediaMetadata(width=1)))
 result=FallbackMediaMetadataProbe([failure,filesystem_like]).probe('in-memory-source')
 assert result.metadata.width==1 and result.warnings==('_FailingProbe failed: ProbeExecutableNotFoundError: unavailable',) and not result.metadata_complete

def test_fallback_filesystem_then_ffprobe_uses_configured_priority_not_probe_class():
 filesystem_like=_RecordingProbe(_probe_result(MediaMetadata(width=800)))
 ffprobe_like=_RecordingProbe(_probe_result(MediaMetadata(width=1920,height=1080,duration_seconds=1,format_name='mp4',bit_rate=1,video_codec='h264',frame_rate=24)))
 result=FallbackMediaMetadataProbe([filesystem_like,ffprobe_like]).probe('in-memory-source')
 assert result.metadata.width==800 and result.metadata.height==1080 and result.metadata_complete

@pytest.mark.parametrize('profile',[
 (MediaMetadata(duration_seconds=1,format_name='mp4',bit_rate=1,width=1),MediaMetadata(height=1,video_codec='h264',frame_rate=24)),
 (MediaMetadata(duration_seconds=1,format_name='mp3',bit_rate=1,audio_codec='aac'),MediaMetadata(audio_sample_rate=48000,audio_channels=2)),
])
def test_fallback_partial_compositions_form_complete_video_or_audio_profile(profile):
 first,second=profile
 result=FallbackMediaMetadataProbe([_RecordingProbe(_probe_result(first)),_RecordingProbe(_probe_result(second))]).probe('source')
 assert result.metadata_complete

@pytest.mark.parametrize('field,first,later',[
 ('width',0,2),('height',1,2),('duration_seconds',0.0,2.0),('frame_rate',1.0,2.0),('bit_rate',0,2),
 ('video_codec','first','later'),('audio_codec','first','later'),('audio_sample_rate',1,2),('audio_channels',1,2),('format_name','','later'),
])
def test_fallback_merge_matrix_ignores_failed_probes_and_preserves_first_falsey_value(field,first,later):
 result=FallbackMediaMetadataProbe([
  _RecordingProbe(_probe_result(MediaMetadata(**{field:first}))),_FailingProbe(OSError('temporary')),
  _RecordingProbe(_probe_result(MediaMetadata(**{field:later}))),
 ]).probe('source')
 assert getattr(result.metadata,field)==first

@pytest.mark.parametrize('metadata',[
 MediaMetadata(width=1,height=1,video_codec='h264',frame_rate=24,format_name='mp4',bit_rate=1),
 MediaMetadata(duration_seconds=1,width=1,height=1,video_codec='h264',frame_rate=24,bit_rate=1),
 MediaMetadata(duration_seconds=1,format_name='mp4',width=1,height=1,video_codec='h264',frame_rate=24),
 MediaMetadata(duration_seconds=1,format_name='mp4',bit_rate=1,width=1,audio_codec='aac',audio_sample_rate=1),
])
def test_fallback_completeness_requires_core_and_one_complete_profile(metadata):
 result=FallbackMediaMetadataProbe([_RecordingProbe(_probe_result(metadata,complete=True))]).probe('source')
 assert not result.metadata_complete

def test_fallback_protocol_and_exception_contracts_are_publicly_consistent():
 assert isinstance(FilesystemMetadataProbe(),MediaMetadataProbe)
 assert isinstance(FFprobeMetadataProbe('fake'),MediaMetadataProbe)
 assert isinstance(FallbackMediaMetadataProbe([_RecordingProbe(_probe_result())]),MediaMetadataProbe)
 assert not isinstance(object(),MediaMetadataProbe) and issubclass(FallbackMediaProbeError,MediaProbeError)

def test_fallback_delegates_source_access_to_children_only(monkeypatch):
 monkeypatch.setattr(Path,'exists',lambda self: pytest.fail('fallback accessed source'))
 source=Path('not-accessed.mp4'); child=_RecordingProbe(_probe_result())
 FallbackMediaMetadataProbe([child]).probe(source)
 assert child.calls[0] is source
