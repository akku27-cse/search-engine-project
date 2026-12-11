from app.config.application_settings import settings

config = settings()
BOT_NAME = "sdsearch"
SPIDER_MODULES = ["app.crawler.spiders"]
USER_AGENT = config.user_agent
# The custom robots middleware also rejects unavailable policies and discovers sitemaps.
ROBOTSTXT_OBEY = True
DOWNLOADER_MIDDLEWARES = {
    "scrapy.downloadermiddlewares.robotstxt.RobotsTxtMiddleware": None,
    "app.crawler.middlewares.crawler_security_middleware.CrawlerSecurityMiddleware": 90,
}
DOWNLOAD_HANDLERS = {
    "http": "app.crawler.pinned_download_handler.PinnedDownloadHandler",
    "https": "app.crawler.pinned_download_handler.PinnedDownloadHandler",
    "file": None,
    "ftp": None,
    "s3": None,
    "data": None,
}
ITEM_PIPELINES = {
    "app.crawler.pipelines.content_processing_pipeline.ContentProcessingPipeline": 100,
    "app.crawler.pipelines.mongodb_storage_pipeline.MongoDBStoragePipeline": 200,
}
TWISTED_REACTOR = "twisted.internet.asyncioreactor.AsyncioSelectorReactor"
CONCURRENT_REQUESTS = config.crawler_concurrent_requests
CONCURRENT_REQUESTS_PER_DOMAIN = config.crawler_concurrent_requests_per_domain
DOWNLOAD_DELAY = config.crawler_download_delay
DOWNLOAD_TIMEOUT = config.crawler_request_timeout
DOWNLOAD_MAXSIZE = config.max_response_size_bytes
AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = max(0.1, DOWNLOAD_DELAY)
AUTOTHROTTLE_MAX_DELAY = max(30, DOWNLOAD_DELAY)
REDIRECT_MAX_TIMES = 5
RETRY_ENABLED = False
METAREFRESH_ENABLED = False
COMPRESSION_ENABLED = False
COOKIES_ENABLED = False
HTTPPROXY_ENABLED = False
TELNETCONSOLE_ENABLED = False
HTTPCACHE_ENABLED = False
HTTPERROR_ALLOW_ALL = True
LOG_ENABLED = False
