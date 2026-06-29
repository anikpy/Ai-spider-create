import json
import re
import os
import asyncio
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from django.conf import settings
from .models import Spider, SpiderGenerationLog
from groq import Groq
from config.config import GROQ_API_KEY

client = Groq(api_key=GROQ_API_KEY)


class SpiderGenerationService:
    """Service class to handle spider generation logic"""
    
    @staticmethod
    async def extract_job_links(start_url: str):
        """Extract job links from the start URL"""
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page()
                await page.goto(str(start_url))
                parsed_url = urlparse(str(start_url))
                base_url = f"{parsed_url.scheme}://{parsed_url.netloc}"
                await page.wait_for_load_state("networkidle")
                html = await page.content()
                soup = BeautifulSoup(html, "html.parser")
                for tag in soup.find_all(["script", "style", "path", "svg", "meta"]):
                    tag.decompose()
                job_links = soup.find_all('a')
                
                prompt1 = (
                        f"After reading the HTML, extract all job links from the following HTML. "
                        f"If the link is not complete then add the base url {base_url} to the link. "
                        "Write them in a Python list, do not include any introduction:\n" +
                        "\n".join(str(tag) for tag in job_links)
                )
                
                chat_completion1 = client.chat.completions.create(
                    messages=[{"role": "user", "content": prompt1}],
                    model="openai/gpt-oss-120b",
                )
                
                step1 = chat_completion1.choices[0].message.content.strip()
                if step1.startswith("```"):
                    step1 = step1.split("\n", 1)[1].rsplit("\n```", 1)[0]
                links = json.loads(step1)
                await page.close()
                await browser.close()
                return links, base_url
        except Exception as e:
            raise Exception(f"Error extracting job links: {str(e)}")

    @staticmethod
    async def generate_spider_code(start_url: str, base_url: str, first_job_url: str):
        """Generate spider code using the existing prompt mechanism"""
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page()
                await page.goto(first_job_url)
                await page.wait_for_load_state("networkidle")
                html2 = await page.content()
                soup2 = BeautifulSoup(html2, "html.parser")
                for tag2 in soup2.find_all([
                    "script", "style", "path", "svg", "meta",
                    'button', 'input', 'textarea', "fieldset",
                    'form', 'head', 'footer', 'iframe'
                ]):
                    tag2.decompose()
                
                # Use the exact same prompt from the original code
                prompt2 = (
                        f"Generate a complete Scrapy spider for job scraping following this EXACT structure:\n\n"

                        f"IMPORTS (copy exactly):\n"
                        f"from jobsitescraper.log_manager import CustomLogger\n"
                        f"import scrapy, re\n"
                        f"import traceback, sys\n"
                        f"from jobsitescraper.utils import env\n"
                        f"from scrapy.exceptions import CloseSpider\n"
                        f"from bs4 import BeautifulSoup\n"
                        f"from datetime import datetime, timezone\n\n"

                        f"CLASS NAME: Extract domain from {base_url} and create class named like 'domainSpider' (e.g., 'AarviaComSpider' for aarvia.com)\n\n"

                        f"CLASS VARIABLES (copy exactly):\n"
                        f"name = '{base_url.replace('https://', '').replace('www.', '')}'\n"
                        f"close_down = False\n"
                        f"config = {{}}\n"
                        f"i = 0\n"
                        f"page_num = 1\n"
                        f"total = 0\n"
                        f"count = -1\n"
                        f"isLive = env('PRODUCTION')\n\n"

                        f"METHOD 1 - __init__(self, _config=None, **kwargs):\n"
                        f"super().__init__(**kwargs)\n"
                        f"if self.isLive == 'True':\n"
                        f"    self.config = _config\n"
                        f"else:\n"
                        f"    self.config = self.get_config()\n\n"

                        f"METHOD 2 - get_config(self) returns dict with EXACT keys:\n"
                        f"SourceKey, BaseUrl, StartUrl, SourceCountry, LangCode, CompanyName, Upload, IsActive, Custom, MaxPagesToCrawl, MaxJobsToCrawl, RecentJobs, DeleteAllJobsOnStart\n"
                        f"VALUES: DeleteAllJobsOnStart=True, MaxPagesToCrawl=10, MaxJobsToCrawl=500, SourceCountry='ch', LangCode='de', Upload=True, IsActive=True, Custom=True, RecentJobs=True\n"
                        f"Set BaseUrl = '{base_url}', StartUrl = '{start_url}'\n\n"

                        f"METHOD 3 - start_requests(self):\n"
                        f"MUST follow this EXACT structure:\n"
                        f"try:\n"
                        f"    CustomLogger.LogEvent(self.config['SourceKey'], 'Spider Started')\n"
                        f"    if self.config.get('RecentJobs', True):\n"
                        f"        yield scrapy.Request(url=self.config['StartUrl'], callback=self.parse_recent, dont_filter=True)\n"
                        f"except Exception as e:\n"
                        f"    CustomLogger.LogEvent(self.config['SourceKey'], str(e))\n"
                        f"    print(traceback.format_exc())\n"
                        f"    sys.stdout.flush()\n\n"

                        f"METHOD 4 - parse_recent(self, response):\n"
                        f"MUST follow this EXACT structure:\n"
                        f"try:\n"
                        f"    website_text = response.body.decode('utf-8')\n"
                        f"    soup = BeautifulSoup(website_text.replace('<', ' <'), 'html.parser')\n"
                        f"    # Extract job links using site-specific selectors\n"
                        f"    # Add pagination logic if needed\n"
                        f"    # For each job link: yield scrapy.Request(job_url, callback=self.parse_job, meta={{'title': job_title, 'loc': job_location}})\n"
                        f"except Exception as e:\n"
                        f"    CustomLogger.LogEvent(self.config['SourceKey'], str(e))\n"
                        f"    print(traceback.format_exc())\n"
                        f"    sys.stdout.flush()\n\n"

                        f"METHOD 5 - parse_job(self, response) - FOLLOW THIS EXACT STRUCTURE:\n"
                        f"def parse_job(self, response):\n"
                        f"    try:\n"
                        f"        if self.close_down:\n"
                        f"            raise CloseSpider('took down by analyzer')\n\n"
                        
                        f"        # Extract job title (adapt selectors based on HTML analysis)\n"
                        f"        jobTitle = response.meta.get('title', '')\n"
                        f"        if jobTitle is not None:\n"
                        f"            jobTitle = jobTitle.strip()\n"
                        f"        else:\n"
                        f"            jobTitle = ''\n\n"
                        
                        f"        # Extract job location (adapt selectors based on HTML analysis)\n"
                        f"        jobLocation = response.meta.get('loc', 'Switzerland')\n"
                        f"        if jobLocation is not None:\n"
                        f"            jobLocation = jobLocation.strip().replace('\\xa0', ' ').replace('|', ',')\n"
                        f"        else:\n"
                        f"            jobLocation = 'Switzerland'\n\n"
                        
                        f"        # Process job description\n"
                        f"        website_text = response.body.decode('utf-8')\n"
                        f"        jobs_soup = BeautifulSoup(website_text.replace('<', ' <'), 'html.parser')\n"
                        f"        # Find job description container using site-specific selector\n"
                        f"        description = jobs_soup.find('div', class_='job-description')  # ADAPT THIS SELECTOR\n"
                        f"        if description is not None:\n"
                        f"            for tag in description.find_all(['a', 'img', 'svg', 'script', 'style', 'footer', 'textarea', 'button', 'path', 'head']):\n"
                        f"                tag.decompose()\n"
                        f"            cleanContent = re.sub(r'\\s+', ' ', description.get_text())\n"
                        f"            rawContent = re.sub(r'\\s+', ' ', str(description))\n"
                        f"        else:\n"
                        f"            cleanContent = ''\n"
                        f"            rawContent = ''\n\n"
                        
                        
                        f"        # Build ad dictionary with EXACT field names\n"
                        f"        ad = {{}}\n"
                        f"        ad['JobTitle'] = jobTitle\n"
                        f"        ad['JobLocation'] = jobLocation\n"
                        f"        ad['companyName'] = companyName\n" #Take it from get_config function using self.config['CompanyName']
                        f"        ad['CompanyLogoFileURL'] = response.xpath('//ANALYZE_HTML_TO_FIND_LOGO_SELECTOR/@src').get() or 'https://via.placeholder.com/150'\n"
                        f"        ad['SourceURL'] = response.url\n"
                        f"        ad['SourceUID'] = response.url\n"
                        f"        ad['SourceCountry'] = self.config['SourceCountry']\n"
                        f"        ad['SourceKey'] = self.config['SourceKey']\n"
                        f"        ad['SourceLangCode'] = self.config['LangCode']\n"
                        f"        ad['CrawlTimestamp'] = datetime.now(timezone.utc).astimezone().isoformat()\n"
                        f"        ad['CleanContent'] = cleanContent\n"
                        f"        ad['RawContent'] = rawContent\n"
                        f"        ad['PostedDate'] = datetime.now(timezone.utc).astimezone().isoformat()\n\n"
                        
                        f"        # Extract contact information using EXACT regex patterns\n"
                        f"        emailList = re.findall(r'\\S+@\\S+', cleanContent.strip('\\n'))\n"
                        f"        phoneList = re.findall(r'[\\+\\(]?[1-9][0-9 \\-\\(\\)]{{8,}}[0-9]', cleanContent.strip('\\n').replace('\\u00a0', ' '))\n"
                        f"        if len(emailList) > 0:\n"
                        f"            ad['JobContactEmails'] = emailList[0]\n"
                        f"        if len(phoneList) > 0:\n"
                        f"            for i in range(len(phoneList)):\n"
                        f"                phone = phoneList[i].strip().strip('(').strip(')')\n"
                        f"                if len(phone) > 0:\n"
                        f"                    ad['JobContactPhone'] = phone\n"
                        f"                    break\n\n"
                        
                        f"        # Upload logic (EXACT structure)\n"
                        f"        if self.config['Upload'] is True:\n"
                        f"            self.count += 1\n"
                        f"            if self.count >= self.config['MaxJobsToCrawl']:\n"
                        f"                self.crawler.engine.close_spider(self, 'Scraped jobs.')\n"
                        f"            else:\n"
                        f"                yield ad\n"
                        f"        else:\n"
                        f"            CustomLogger.LogEvent(self.config['SourceKey'], 'Scraped But not uploaded')\n\n"
                        
                        f"    except Exception as e:\n"
                        f"        CustomLogger.LogEvent(self.config['SourceKey'], str(e))\n"
                        f"        print(traceback.format_exc())\n"
                        f"        sys.stdout.flush()\n\n"

                        f"METHOD 6 - close(self, reason):\n"
                        f"try:\n"
                        f"    CustomLogger.LogEvent(self.config['SourceKey'], f'Crawler Stopped, Total Jobs: {{self.count}}')\n"
                        f"except Exception as e:\n"
                        f"    CustomLogger.LogEvent(self.config['SourceKey'], str(e))\n\n"

                        f"CRITICAL STRUCTURE REQUIREMENTS:\n"
                        f"- Use EXACT method signatures and variable names as shown above\n"
                        f"- Follow the exact parse_job structure with proper error handling\n"
                        f"- Use BeautifulSoup for HTML parsing with exact tag removal list\n"
                        f"- Apply exact regex patterns for email/phone extraction\n"
                        f"- Use exact timestamp format: datetime.now(timezone.utc).astimezone().isoformat()\n"
                        f"- Include exact upload logic with count increment and spider closing\n"
                        f"- Use exact error logging: CustomLogger.LogEvent(self.config['SourceKey'], str(e))\n"
                        f"- NO comments in code\n"
                        f"- Adapt only the HTML selectors based on the provided HTML analysis\n\n"

                        f"HTML ANALYSIS INSTRUCTIONS:\n"
                        f"- Analyze the provided HTML to find correct selectors for:\n"
                        f"  1. Job listing links in parse_recent method\n"
                        f"  2. Job title XPath selector in job detail pages (NOT from listing page)\n"
                        f"  3. Job location XPath selector in job detail pages (NOT from listing page)\n"
                        f"  4. Job description container selector\n"
                        f"  5. Company name extraction\n"
                        f"  6. Company logo URL extraction\n"
                        f"  7. Pagination links (if present)\n"
                        f"- IMPORTANT: Job title and location must be extracted from individual job detail pages using XPath\n"
                        f"- DO NOT pass job title/location via meta data from parse_recent to parse_job\n"
                        f"- If heavy JavaScript is detected, add scrapy-playwright middleware\n\n"

                        f"OUTPUT FORMAT:\n"
                        f"=== SPIDER CODE ===\n"
                        f"[Complete spider class with exact structure]\n\n"
                        f"=== JSON CONFIGURATION ===\n"
                        f"{{\n"
                        f"  \"SourceKey\": \"domain_without_https_and_www\",\n"
                        f"  \"BaseUrl\": \"{base_url}\",\n"
                        f"  \"StartUrl\": \"{start_url}\",\n"
                        f"  \"SourceCountry\": \"ch\",\n"
                        f"  \"LangCode\": \"de\",\n"
                        f"  \"CompanyName\": \"extracted_company_name\",\n"
                        f"  \"SpiderClass\": \"generated_spider_class_name\",\n"
                        f"  \"SpiderFileName\": \"source_key_with_dots_replaced_by_underscores\",\n"
                        f"  \"Upload\": true,\n"
                        f"  \"IsActive\": true,\n"
                        f"  \"Custom\": true,\n"
                        f"  \"HasError\": false,\n"
                        f"  \"Depth\": 1\n"
                        f"}}\n\n"

                        f"ANALYZE THIS HTML TO DETERMINE CORRECT SELECTORS:\n"
                        + str(soup2)
                    )
                                
                chat_completion2 = client.chat.completions.create(
                    messages=[{"role": "user", "content": prompt2}],
                    model="openai/gpt-oss-120b"
                )
                
                raw_output = chat_completion2.choices[0].message.content
                await page.close()
                await browser.close()
                
                spider_code, config_json = SpiderGenerationService.parse_llm_output(raw_output)
                if not spider_code or not config_json:
                    raise Exception(f"Failed to parse LLM output properly. Raw output: {raw_output[:200]}...")
                
                return spider_code, config_json
        except Exception as e:
            raise Exception(f"Error generating spider code: {str(e)}")

    @staticmethod
    def parse_llm_output(raw_output):
        """Parse the LLM output to extract spider code and config JSON"""
        try:
            if isinstance(raw_output, str):
                if raw_output.strip().startswith('{') and '"spider_code"' in raw_output:
                    try:
                        data = json.loads(raw_output)
                        spider_code = data.get("spider_code", "")
                        config_json = data.get("json_config", {})
                        if spider_code:
                            spider_code = spider_code.replace('\\n', '\n')
                            spider_code = spider_code.replace('\\t', '    ')
                            spider_code = spider_code.replace('\\"', '"')
                            spider_code = spider_code.replace("\\'", "'")
                        return spider_code, config_json
                    except json.JSONDecodeError:
                        pass
                
                content = raw_output
                python_match = re.search(r'=== SPIDER CODE ===.*?```python\n(.*?)\n```', content, re.DOTALL)
                if not python_match:
                    python_match = re.search(r'```python\n(.*?)\n```', content, re.DOTALL)
                if python_match:
                    spider_code = python_match.group(1).strip()
                else:
                    spider_match = re.search(r'=== SPIDER CODE ===(.*?)=== JSON CONFIGURATION ===', content, re.DOTALL)
                    if spider_match:
                        spider_code = spider_match.group(1).strip()
                        spider_code = re.sub(r'```python\n?|```\n?', '', spider_code)
                    else:
                        spider_code = None
                
                json_match = re.search(r'=== JSON CONFIGURATION ===.*?```json\n(.*?)\n```', content, re.DOTALL)
                if not json_match:
                    json_match = re.search(r'```json\n(.*?)\n```', content, re.DOTALL)
                if json_match:
                    try:
                        config_json = json.loads(json_match.group(1).strip())
                    except json.JSONDecodeError:
                        config_json = None
                else:
                    json_content_match = re.search(r'=== JSON CONFIGURATION ===(.*?)(?:$|\n===)', content, re.DOTALL)
                    if json_content_match:
                        json_content = json_content_match.group(1).strip()
                        json_content = re.sub(r'```json\n?|```\n?', '', json_content)
                        try:
                            config_json = json.loads(json_content)
                        except json.JSONDecodeError:
                            config_json = None
                    else:
                        config_json = None
                
                return spider_code, config_json
            
            elif isinstance(raw_output, dict):
                spider_code = raw_output.get("spider_code", "")
                config_json = raw_output.get("json_config", {})
                if spider_code:
                    spider_code = spider_code.replace('\\n', '\n')
                    spider_code = spider_code.replace('\\t', '    ')
                    spider_code = spider_code.replace('\\"', '"')
                    spider_code = spider_code.replace("\\'", "'")
                return spider_code, config_json

            return None, None

        except Exception as e:
            print(f"Error parsing LLM output: {e}")
            return None, None

    @staticmethod
    def save_spider_files(spider_code: str, config_json: dict):
        """Save spider files to the filesystem"""
        try:
            spiders_dir = settings.SPIDERS_DIR
            if not os.path.exists(spiders_dir):
                os.makedirs(spiders_dir)
            
            spider_name = config_json['SpiderFileName']
            spider_folder = os.path.join(spiders_dir, spider_name)
            if not os.path.exists(spider_folder):
                os.makedirs(spider_folder)
            
            spider_filename = f"{spider_name}.py"
            config_filename = f"{spider_name}_config.json"
            spider_filepath = os.path.join(spider_folder, spider_filename)
            config_filepath = os.path.join(spider_folder, config_filename)
            
            spider_exists = os.path.exists(spider_filepath)
            config_exists = os.path.exists(config_filepath)
            
            with open(spider_filepath, 'w', encoding='utf-8') as f:
                f.write(spider_code)
            
            with open(config_filepath, 'w', encoding='utf-8') as f:
                json.dump(config_json, f, indent=2)
            
            return {
                'spider_folder': spider_folder,
                'spider_filepath': spider_filepath,
                'config_filepath': config_filepath,
                'action': 'updated' if (spider_exists or config_exists) else 'created'
            }
        except Exception as e:
            raise Exception(f"Error saving spider files: {str(e)}")
