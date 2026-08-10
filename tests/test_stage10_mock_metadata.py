from app.application.ai_engine import AiEngine
def test_mock_metadata_is_deterministic_and_selected_only():
 prompt="Topic: Demo\nRequested outputs:\n- title: 2 (limit 100)\n- hashtags: 3 (limit 15)"
 engine=AiEngine.offline_default()
 first=engine.generate("metadata",prompt,require_json=True)
 second=engine.generate("metadata",prompt,require_json=True)
 assert first==second
 assert set(first.structured_data["values"])=={"title","hashtags"}
 assert len(first.structured_data["values"]["title"])==2
 assert len(first.structured_data["values"]["hashtags"])==3
