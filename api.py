from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional
import json
import re
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
import asyncio

app = FastAPI(title="Spider Generator API")


class SpiderConfig(BaseModel):
    start_url: str
    source_key: str
    company_name: str
    company_logo: str
    job_title_xpath: str
    job_location_xpath: str
    job_content_xpath: str
    source_country: str
    lang_code: str
    job_link: str
    playwright: Optional[bool] = None
    playwright_selector: Optional[str] = None


async def generate_job_spider(start_url, source_key, company_name, company_logo, job_title_xpath,
                              job_location_xpath, job_content_xpath, source_country, lang_code,
                              job_link, playwright_selector: Optional[str] = None, playwright: Optional[bool] = None):
    parsed_url = urlparse(start_url)
    base_url = f"{parsed_url.scheme}://{parsed_url.netloc}"
    domain = source_key.replace('www.', '').replace('.', '_')
    domain_clean = re.sub(r'[^a-zA-Z]', '', domain)
    spider_class_name = f"{domain_clean.title().replace('_', '')}Spider"
    # spider_name = parsed_url.netloc.replace('www.', '')
    # source_key = parsed_url.netloc.replace('www.', '')

    needs_playwright = False
    if playwright is not None:
        needs_playwright = playwright
    else:
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page()
                await page.goto(start_url, timeout=30000)
                await page.wait_for_load_state("networkidle", timeout=15000)
                await page.wait_for_timeout(2000)
                html = await page.content()
                await browser.close()
                js_indicators = ['react', 'angular', 'vue', 'javascript', 'jquery', 'svelte', 'next.js', 'nuxt',
                                 'gatsby']
                has_js = any(indicator in html.lower() for indicator in js_indicators)
                soup = BeautifulSoup(html, 'html.parser')
                has_scripts = len(soup.find_all('script')) > 0
                needs_playwright = has_js or has_scripts
        except Exception as e:
            print(f"JavaScript detection failed: {str(e)}")
            needs_playwright = True

    if needs_playwright:
        page_methods = [
            "PageMethod('wait_for_timeout', 17000)"
        ]
        if playwright_selector:
            page_methods.append(f"PageMethod('wait_for_selector', '{playwright_selector}')")

        start_request_method = f"""yield scrapy.Request(
                    url=self.config['StartUrl'], 
                    callback=self.parse_recent, 
                    dont_filter=True,
                    meta={{
                        'playwright': True,
                        "playwright_context": "new",
                        'playwright_page_methods': [
                            {', '.join(page_methods)}
                        ]
                    }}
                )"""
        playwright_import = "\nfrom scrapy_playwright.page import PageMethod"
    else:
        start_request_method = "yield scrapy.Request(url=self.config['StartUrl'], callback=self.parse_recent, dont_filter=True)"
        playwright_import = ""

    spider_code = f"""
from jobsitescraper.log_manager import CustomLogger
import scrapy, re
import traceback, sys
from jobsitescraper.utils import env
from scrapy.exceptions import CloseSpider
from bs4 import BeautifulSoup, Comment{playwright_import}
from datetime import datetime, timezone

class {spider_class_name}(scrapy.Spider):
    name = '{source_key}'
    close_down = False
    config = {{}}
    i = 0
    page_num = 1
    total = 0
    count = 0
    isLive = env('PRODUCTION')

    def __init__(self, _config=None, **kwargs):
        super().__init__(**kwargs)
        if self.isLive == 'True':
            self.config = _config
        else:
            self.config = self.get_config()

    def get_config(self):
        config = {{}}
        config["SourceKey"] = '{source_key}'
        config["BaseUrl"] = '{base_url}'
        config["StartUrl"] = '{start_url}'
        config["CompanyName"] = '{company_name}'
        config["SourceCountry"] = '{source_country}'
        config["LangCode"] = '{lang_code}'
        config["Upload"] = True
        config["IsActive"] = True
        config["Custom"] = True
        config["MaxPagesToCrawl"] = 10
        config["MaxJobsToCrawl"] = 500
        config["RecentJobs"] = True
        config["DeleteAllJobsOnStart"] = True
        return config

    def start_requests(self):
        try:
            CustomLogger.LogEvent(self.config['SourceKey'], 'Spider Started')
            if self.config.get('RecentJobs', True):
                {start_request_method}
        except Exception as e:
            CustomLogger.LogEvent(self.config['SourceKey'], str(e))
            print(traceback.format_exc())
            sys.stdout.flush()

    def parse_recent(self, response):
        try:
            job_links = response.xpath('{job_link}').getall()
            for link in job_links:
                if link.startswith('/'):
                    job_url = self.config['BaseUrl'] + link
                elif not link.startswith('http'):
                    job_url = self.config['BaseUrl'] + '/' + link
                else:
                    job_url = link
                meta = {{}}
                yield scrapy.Request(job_url, callback=self.parse_job, dont_filter=True, meta=meta)
        except Exception as e:
            CustomLogger.LogEvent(self.config['SourceKey'], str(e))
            print(traceback.format_exc())
            sys.stdout.flush()

    def parse_job(self, response):
        try:
            if self.close_down:
                raise CloseSpider('took down by analyzer')

            jobTitle = response.xpath('{job_title_xpath}').get()
            if jobTitle is not None:
                jobTitle = jobTitle.strip()
            else:
                jobTitle = ''

            jobLocation = None
            if '{job_location_xpath}'.strip().startswith(("/", ".", "@")):
                jobLocation = response.xpath('{job_location_xpath}').get()
                if jobLocation is not None:
                    jobLocation = jobLocation.strip().replace('\xa0', ' ').replace('|', ',')
            else:
                jobLocation = '{job_location_xpath}'.strip()
            if not jobLocation:
                jobLocation = '{source_country}'

            website_text = response.xpath('{job_content_xpath}').get()
            if website_text:
                description = BeautifulSoup(website_text.replace('<', ' <'), 'html.parser')
                if description is not None:
                    for tag in description.find_all(['a', 'img', 'svg', 'script', 'style', 'footer', 'textarea', 'button', 'path', 'head']):
                        tag.decompose()
                    for comment in description.find_all(string=lambda text: isinstance(text, Comment)):
                        comment.extract()
                    cleanContent = re.sub(r'\\s+', ' ', description.get_text())
                    rawContent = re.sub(r'\\s+', ' ', str(description))
                else:
                    cleanContent = ''
                    rawContent = ''
            else:
                cleanContent = ''
                rawContent = ''

            ad = {{}}
            ad['JobTitle'] = jobTitle
            ad['JobLocation'] = jobLocation
            ad['companyName'] = self.config['CompanyName']
            ad['CompanyLogoFileURL'] = '{company_logo}'
            ad['SourceURL'] = response.url
            ad['SourceUID'] = response.url
            ad['SourceCountry'] = self.config['SourceCountry']
            ad['SourceKey'] = self.config['SourceKey']
            ad['SourceLangCode'] = self.config['LangCode']
            ad['CrawlTimestamp'] = datetime.now(timezone.utc).astimezone().isoformat()
            ad['CleanContent'] = cleanContent
            ad['RawContent'] = rawContent
            ad['PostedDate'] = datetime.now(timezone.utc).astimezone().isoformat()

            emailList = re.findall(r'\\S+@\\S+', cleanContent.strip('\\n'))
            phoneList = re.findall(r'[\\+\\(]?[1-9][0-9 \\-\\(\\)]{{8,}}[0-9]', cleanContent.strip('\\n').replace('\\u00a0', ' '))
            if len(emailList) > 0:
                ad['JobContactEmails'] = emailList[0]
            if len(phoneList) > 0:
                for i in range(len(phoneList)):
                    phone = phoneList[i].strip().strip('(').strip(')')
                    if len(phone) > 0:
                        ad['JobContactPhone'] = phone
                        break

            if self.config['Upload'] is True:
                self.count += 1
                if self.count >= self.config['MaxJobsToCrawl']:
                    self.crawler.engine.close_spider(self, 'Scraped jobs.')
                else:
                    yield ad
            else:
                CustomLogger.LogEvent(self.config['SourceKey'], 'Scraped But not uploaded')

        except Exception as e:
            CustomLogger.LogEvent(self.config['SourceKey'], str(e))
            print(traceback.format_exc())
            sys.stdout.flush()

    def close(self, reason):
        try:
            CustomLogger.LogEvent(self.config['SourceKey'], f'Crawler Stopped, Total Jobs: {{self.count}}')
        except Exception as e:
            CustomLogger.LogEvent(self.config['SourceKey'], str(e))
    """

    config = {
        "SourceKey": source_key,
        "BaseUrl": base_url,
        "StartUrl": start_url,
        "SourceCountry": source_country,
        "LangCode": lang_code,
        "CompanyName": company_name,
        "SpiderClass": spider_class_name,
        "SpiderFileName": source_key.replace('.', '_'),
        "Upload": True,
        "IsActive": True,
        "Custom": True,
        "HasError": False,
        "Depth": 1
    }

    return {
        'spider_code': spider_code,
        'config': config,
        'needs_playwright': needs_playwright,
        'spider_class_name': spider_class_name,
        'spider_file_name': source_key.replace('.', '_')
    }


@app.post("/generate-spider")
async def generate_spider(config: SpiderConfig):
    try:
        result = await generate_job_spider(
            start_url=config.start_url,
            source_key=config.source_key,
            company_name=config.company_name,
            company_logo=config.company_logo,
            job_title_xpath=config.job_title_xpath,
            job_location_xpath=config.job_location_xpath,
            job_content_xpath=config.job_content_xpath,
            source_country=config.source_country,
            lang_code=config.lang_code,
            job_link=config.job_link,
            playwright_selector=config.playwright_selector,
            playwright=config.playwright
        )
        return {
            "spider_code": result['spider_code'],
            "config": result['config'],
            "needs_playwright": result['needs_playwright'],
            "spider_class_name": result['spider_class_name'],
            "spider_file_name": result['spider_file_name']
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
