"""官网访问流量分类唯一规则：区分 AI 检索/代查代理与普通爬虫。"""
import re

# AI 检索与实时帮咨询者收集数据的代理（优先于普通爬虫规则匹配）
AI_PATTERNS = [
    (re.compile(r'ChatGPT-User', re.I), 'ChatGPT-User（实时代查）'),
    (re.compile(r'OAI-SearchBot', re.I), 'OAI-SearchBot（ChatGPT搜索）'),
    (re.compile(r'GPTBot', re.I), 'GPTBot（OpenAI）'),
    (re.compile(r'Perplexity-User', re.I), 'Perplexity-User（实时代查）'),
    (re.compile(r'PerplexityBot', re.I), 'PerplexityBot（Perplexity搜索）'),
    (re.compile(r'Claude-User', re.I), 'Claude-User（实时代查）'),
    (re.compile(r'Claude-SearchBot', re.I), 'Claude-SearchBot（Claude搜索）'),
    (re.compile(r'ClaudeBot|anthropic-ai', re.I), 'ClaudeBot（Anthropic）'),
    (re.compile(r'meta-externalagent|meta-externalfetcher', re.I), 'Meta AI 检索'),
    (re.compile(r'Applebot-Extended', re.I), 'Apple AI'),
    (re.compile(r'Google-Extended', re.I), 'Google Gemini/AI'),
    (re.compile(r'DuckAssistBot', re.I), 'DuckDuckGo AI'),
    (re.compile(r'Amazonbot', re.I), 'Amazon AI'),
    (re.compile(r'MistralAI-User', re.I), 'Mistral AI'),
    (re.compile(r'YouBot', re.I), 'You.com AI'),
    (re.compile(r'cohere-ai', re.I), 'Cohere AI'),
]

# 普通搜索引擎、社媒预览、SEO 抓取及脚本/无头爬虫
BOT_PATTERNS = [
    (re.compile(r'Googlebot|GoogleOther|Google-InspectionTool|Storebot-Google|AdsBot-Google|Mediapartners-Google', re.I), 'Google 爬虫'),
    (re.compile(r'bingbot|BingPreview|msnbot', re.I), 'Bing 爬虫'),
    (re.compile(r'Applebot', re.I), 'Apple 爬虫'),
    (re.compile(r'Baiduspider', re.I), '百度爬虫'),
    (re.compile(r'YandexBot|YandexImages|Yandex', re.I), 'Yandex 爬虫'),
    (re.compile(r'DuckDuckBot', re.I), 'DuckDuckGo 爬虫'),
    (re.compile(r'Sogou|360Spider|Bytespider|PetalBot|Qwantify|SeznamBot|NaverBot', re.I), '搜索引擎爬虫'),
    (re.compile(r'Pinterestbot|facebookexternalhit|Facebot|FacebookCatalog|WhatsApp|Twitterbot|LinkedInBot|Slackbot|Discordbot|TelegramBot|KakaoTalk|line-poker', re.I), '社媒链接预览'),
    (re.compile(r'SemrushBot|AhrefsBot|MJ12bot|DotBot|Barkrowler|DataForSeoBot|Screaming Frog', re.I), 'SEO 抓取爬虫'),
    (re.compile(r'HeadlessChrome|Playwright|Puppeteer|Selenium|PhantomJS', re.I), '无头浏览器/脚本'),
    (re.compile(r'curl/|wget/|python-requests|python-urllib|Go-http-client|Java/|okhttp|axios|node-fetch|libwww|Scrapy|HttpClient|l9explore|zgrab|masscan|censys|shodan|nuclei|uptime|pingdom|statuscake|monitoring|check_http|bot\b|crawl|spider|slurp', re.I), '脚本/自动化爬虫'),
]

# 针对旧日志（未记录 User-Agent 前）的已知搜索引擎固定 IP 段兜底
LEGACY_BOT_IP_SQL = "(i.ip LIKE '66.249.%' OR i.ip LIKE '17.166.%' OR i.ip LIKE '116.179.%')"
LEGACY_BOT_REASON = '已知搜索引擎爬虫IP段'


def classify_ua(ua):
    """返回 ('ai', label) 或 ('bot', label)；普通浏览器返回 None。"""
    if not isinstance(ua, str) or not ua.strip():
        return None
    for pattern, label in AI_PATTERNS:
        if pattern.search(ua):
            return ('ai', label)
    for pattern, label in BOT_PATTERNS:
        if pattern.search(ua):
            return ('bot', label)
    return None
