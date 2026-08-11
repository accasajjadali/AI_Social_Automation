from app.application.subtitle_delivery import build_burnin_command,escape_ffmpeg_subtitle_path
def test_windows_subtitle_filter_uses_argument_list_and_escaped_path(tmp_path):
 command=build_burnin_command('ffmpeg',tmp_path/'source.mp4',tmp_path/'captions.srt',tmp_path/'out.mp4')
 assert command.arguments[0]=='ffmpeg' and '\\:' in command.arguments[5] and command.output_path.name=='out.mp4'
