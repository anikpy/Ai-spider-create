import json
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


def generate_job_spider(start_url, source_key, company_name, company_logo, job_title_xpath,
                        job_location_xpath, job_content_xpath, source_country, lang_code, job_link_xpath):
    """
    Generate a Scrapy spider based on user inputs following exact structure requirements
    """

    # Parse URL to get domain info
    parsed_url = urlparse(start_url)
    base_url = f"{parsed_url.scheme}://{parsed_url.netloc}"
    domain = source_key.netloc.replace('www.', '').replace('.', '_')

    # Generate class and file names
    spider_class_name = f"{domain.title().replace('_', '')}Spider"
    # spider_name = parsed_url.netloc.replace('www.', '')
    # source_key = parsed_url.netloc.replace('www.', '')

    # Quick JavaScript detection
    needs_playwright = False
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(start_url, timeout=15000)
            page.wait_for_load_state("networkidle", timeout=10000)
            html = page.content()
            browser.close()

            # Simple JS detection
            if 'react' in html.lower() or 'angular' in html.lower() or 'vue' in html.lower():
                needs_playwright = True
    except:
        needs_playwright = False

    # Prepare start_requests method
    if needs_playwright:
        start_request_method = """yield scrapy.Request(
                    url=self.config['StartUrl'], 
                    callback=self.parse_recent, 
                    dont_filter=True,
                    meta={
                        'playwright': True,
                        'playwright_page_methods': [
                            PageMethod('wait_for_load_state', 'networkidle'),
                        ]
                    }
                )"""
        playwright_import = "\nfrom scrapy_playwright.page import PageMethod"
    else:
        start_request_method = "yield scrapy.Request(url=self.config['StartUrl'], callback=self.parse_recent, dont_filter=True)"
        playwright_import = ""


    # Generate complete spider code
    spider_code = f"""from jobsitescraper.log_manager import CustomLogger
import scrapy, re
import traceback, sys
from jobsitescraper.utils import env
from scrapy.exceptions import CloseSpider
from bs4 import BeautifulSoup{playwright_import}
from datetime import datetime, timezone

class {spider_class_name}(scrapy.Spider):
    name = '{source_key}'
    close_down = False
    config = {{}}
    i = 0
    page_num = 1
    total = 0
    count = -1
    isLive = env('PRODUCTION')

    def __init__(self, _config=None, **kwargs):
        super().__init__(**kwargs)
        if self.isLive == 'True':
            self.config = _config
        else:
            self.config = self.get_config()

    def get_config(self):
        return {{
            'SourceKey': '{source_key}',
            'BaseUrl': '{base_url}',
            'StartUrl': '{start_url}',
            'SourceCountry': '{source_country}',
            'LangCode': '{lang_code}',
            'CompanyName': '{company_name}',
            'Upload': True,
            'IsActive': True,
            'Custom': True,
            'MaxPagesToCrawl': 10,
            'MaxJobsToCrawl': 500,
            'RecentJobs': True,
            'DeleteAllJobsOnStart': True
        }}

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
            job_links = response.xpath('{job_link_xpath}').getall()
            for link in job_links:
                if link.startswith('/'):
                    job_url = self.config['BaseUrl'] + link
                elif not link.startswith('http'):
                    job_url = self.config['BaseUrl'] + '/' + link
                else:
                    job_url = link
                yield scrapy.Request(job_url, callback=self.parse_job, dont_filter=True)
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

            jobLocation = response.xpath('{job_location_xpath}').get()
            if jobLocation is not None:
                jobLocation = jobLocation.strip().replace('\\xa0', ' ').replace('|', ',')
            else:
                jobLocation = '{source_country.upper()}'

            website_text = response.xpath('{job_content_xpath}').get()
            if website_text:
                description = BeautifulSoup(website_text.replace('<', ' <'), 'html.parser')
                if description is not None:
                    for tag in description.find_all(['a', 'img', 'svg', 'script', 'style', 'footer', 'textarea', 'button', 'path', 'head']):
                        tag.decompose()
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
            ad['CompanyLogoFileURL'] = '{company_logo}' or 'https://via.placeholder.com/150'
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
            CustomLogger.LogEvent(self.config['SourceKey'], str(e))"""

    # Generate JSON configuration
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
        "Depth": 1,
        "UsesPlaywright": needs_playwright
    }

    return {
        'spider_code': spider_code,
        'config': config,
        'needs_playwright': needs_playwright,
        'spider_class_name': spider_class_name,
        'spider_file_name': source_key.replace('.', '_')
    }


# Example usage - Clean version
if __name__ == "__main__":
    result = generate_job_spider(
        start_url='https://aarvia.ch/jobs-and-lehrstellen/aktuelle-stellenangebote',
        source_key='aarvia.ch',
        company_name='Aarvia',
        company_logo='https://aarvia.ch/logo.png',
        job_title_xpath='//h1[@class="job-title"]/text()',
        job_location_xpath='//span[@class="job-location"]/text()',
        job_content_xpath='//div[@class="job-description"]',
        source_country='ch',
        lang_code='de',
        job_link_xpath='//div[@class="link"]'
    )

    print("=== SPIDER CODE ===")
    print(result['spider_code'])
    print("\n=== JSON CONFIGURATION ===")
    print(json.dumps(result['config'], indent=2))