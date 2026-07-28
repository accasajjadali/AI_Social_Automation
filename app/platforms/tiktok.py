class TikTokPublishingBoundary:
 """Injectable boundary; concrete HTTP transport is intentionally out of scope."""
 def initialise(self,credentials,upload):raise NotImplementedError("TikTok publishing boundary is not configured")
 def transfer(self,credentials,upload,session):raise NotImplementedError("TikTok publishing boundary is not configured")
 def publish(self,credentials,upload,transfer):raise NotImplementedError("TikTok publishing boundary is not configured")
 def poll(self,credentials,publish_id):raise NotImplementedError("TikTok publishing boundary is not configured")
