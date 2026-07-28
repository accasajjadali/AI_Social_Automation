from pydantic import BaseModel, Field
class NoopPayload(BaseModel): message:str=""; fail:bool=False; permanent:bool=False
class ValidateContentPayload(BaseModel): content_asset_id:str
class ScanProjectPayload(BaseModel): workspace_id:str;project_id:str
class ValidateAccountPayload(BaseModel): account_id:str
class ScheduledPublishPlaceholderPayload(BaseModel): message:str=""
class VerifyYouTubeConnectionPayload(BaseModel): workspace_id:str;social_account_id:str
class YouTubeUploadPayload(BaseModel): workspace_id:str;social_account_id:str;youtube_upload_id:str
class YouTubePostUploadPayload(BaseModel): workspace_id:str;social_account_id:str;youtube_upload_id:str
class FacebookUploadPayload(BaseModel): workspace_id:str;social_account_id:str;facebook_upload_id:str
class InstagramUploadPayload(BaseModel): workspace_id:str;social_account_id:str;instagram_upload_id:str
class TikTokUploadPayload(BaseModel): workspace_id:str;social_account_id:str;tiktok_upload_id:str
class JobCreate(BaseModel): job_type:str; payload:dict; priority:str="normal"; max_attempts:int=Field(default=3,ge=1)
