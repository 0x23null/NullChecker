import sys
import shlex
try:
    import pipes
except ImportError:
    sys.modules['pipes'] = shlex

from seleniumbase import SB
import requests
import json
import base64
import re
import time
import urllib3
import concurrent.futures
from datetime import datetime
from urllib.parse import urlparse, parse_qs
from colorama import Fore, Style, init

# Khởi tạo màu sắc & tắt cảnh báo SSL
init(autoreset=True)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ==============================================================================
# PHẦN 1: GIAO DIỆN & TIỆN ÍCH (UI UTILS)
# ==============================================================================
class UI:
    @staticmethod
    def banner():
        print(Fore.CYAN + Style.BRIGHT + r"""
  ███╗   ██╗██╗   ██╗██╗   ██╗ █████╗ ██╗     ██╗      ██████╗ 
  ████╗  ██║██║   ██║██║   ██║██╔══██╗██║     ██║     ██╔═████╗
  ██╔██╗ ██║██║   ██║██║   ██║███████║██║     ██║     ██║██╔██║
  ██║╚██╗██║██║   ██║╚██╗ ██╔╝██╔══██║██║     ██║     ████╔╝██║
  ██║ ╚████║╚██████╔╝ ╚████╔╝ ██║  ██║███████╗███████╗╚██████╔╝
  ╚═╝  ╚═══╝ ╚═════╝   ╚═══╝  ╚═╝  ╚═╝╚══════╝╚══════╝ ╚═════╝
        >>> VALORANT CHECKER | Code by 0x23null <<<
        """)
        print(Fore.WHITE + "─" * 70)

    @staticmethod
    def log(step, message):
        print(f"{Fore.YELLOW}[{step}]{Fore.RESET} {message}")

    @staticmethod
    def success(message):
        print(f"{Fore.GREEN}[✔] {message}{Fore.RESET}")

    @staticmethod
    def error(message):
        print(f"{Fore.RED}[✘] {message}{Fore.RESET}")

    @staticmethod
    def info(label, value):
        print(f"{Fore.CYAN}│ {Fore.WHITE}{label:<12} : {Fore.GREEN}{value}{Fore.RESET}")

# ==============================================================================
# PHẦN 2: AUTHENTICATION & EMAIL SCRAPER (SELENIUM BASE)
# ==============================================================================
class RiotAuth:
    def __init__(self):
        self.access_token = None
        self.id_token = None
        self.real_email = "Unknown"

    def login_and_get_token(self, username, password):
        UI.log("AUTH", f"Đang đăng nhập tài khoản: {Fore.CYAN}{username}")
        
        with SB(uc=True, test=True, headless=True) as sb:
            try:
                # 1. Đăng nhập vào trang Support (để lấy Email gốc)
                sb.open("https://support-leagueoflegends.riotgames.com/login")
                sb.wait_for_element("input[name='username']", timeout=20)
                sb.type("input[name='username']", username)
                sb.type("input[name='password']", password + "\n")
                
                UI.log("AUTH", "Đang xác thực...")
                
                # Chờ login thành công
                start_wait = time.time()
                login_success = False
                while time.time() - start_wait < 30:
                    curr = sb.get_current_url()
                    if "support-leagueoflegends.riotgames.com" in curr and "auth.riotgames.com" not in curr and "login" not in curr:
                        login_success = True
                        break
                    if sb.is_element_visible(".mobile-error-text"):
                        UI.error("Sai mật khẩu!")
                        return False
                    if "multifactor" in curr:
                        UI.error("Tài khoản dính 2FA (Bảo mật 2 lớp). Không thể check.")
                        return False
                    time.sleep(1)

                if not login_success:
                    UI.error("Timeout: Không thể đăng nhập.")
                    return False

                # 2. Scrape Email từ Source HTML
                UI.log("EMAIL", "Đang quét Email ẩn...")
                time.sleep(2)
                html_content = sb.get_page_source()
                emails = re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', html_content)
                
                ignore_list = ["riotgames", "sentry", "google", "facebook", "twitter", "zendesk", "apple", "xbox"]
                for e in set(emails):
                    if not any(junk in e for junk in ignore_list):
                        self.real_email = e
                        break
                UI.success(f"Tìm thấy Email: {self.real_email}")

                # 3. Lấy Access Token từ Riot Client URL
                UI.log("TOKEN", "Đang lấy Access Token...")
                token_url = "https://auth.riotgames.com/authorize?redirect_uri=http://localhost/redirect&client_id=riot-client&response_type=token%20id_token&nonce=1&scope=openid%20link%20ban%20lol_region%20account%20email%20phone"
                sb.open(token_url)
                
                start_token_wait = time.time()
                while time.time() - start_token_wait < 15:
                    try:
                        target_info = sb.driver.execute_cdp_cmd('Target.getTargetInfo', {})
                        curr_url = target_info['targetInfo']['url']
                        if "access_token" in curr_url:
                            parsed = urlparse(curr_url)
                            fragment = parsed.fragment
                            params = parse_qs(fragment)
                            self.access_token = params.get('access_token', [None])[0]
                            self.id_token = params.get('id_token', [None])[0]
                            if self.access_token:
                                UI.success("Đã lấy được Token!")
                                return True
                    except: pass
                    time.sleep(0.5)
                
                UI.error("Không lấy được Token.")
                return False

            except Exception as e:
                UI.error(f"Lỗi hệ thống: {e}")
                return False

# ==============================================================================
# PHẦN 3: VALORANT DATA CHECKER (REQUESTS API)
# ==============================================================================
class ValoChecker:
    def __init__(self, access_token, id_token, real_email):
        self.access_token = access_token
        self.id_token = id_token
        self.real_email = real_email
        self.headers = {}
        self.puuid = ""
        self.region = "ap"
        self.client_version = "release-09.11-shipping-15-2989129"
        self.entitlements_token = ""
        self.user_data = {}
        
        # Database
        self.db = {"skins": {}, "levels": {}, "buddies": {}, "skin_tiers": {}}
        self.ITEM_TYPES = {
            "skins": "e7c63390-eda7-46e0-bb7a-a6abdacd2433",
            "buddies": "dd3bf334-87f3-40bd-b043-682a57a8dc3a"
        }
        self.TIER_MAP = {
            "411e4a55-4e59-77b9-914a-53950ee63ce0": f"{Fore.YELLOW}ULTRA",
            "e046854e-406c-37f4-6607-19a9ba8426fc": f"{Fore.LIGHTRED_EX}EXCLUSIVE",
            "60bca009-4182-7998-dee7-b8a2558dc369": f"{Fore.MAGENTA}PREMIUM",
            "0cebb8be-46d7-c12a-d306-e9907bfc5a25": f"{Fore.GREEN}DELUXE",
            "12683d76-48d7-8184-2d2b-f13ea1945b0c": f"{Fore.BLUE}SELECT"
        }
        self.RANK_NAMES = {
            0: "UNRANKED", 3: "IRON 1", 4: "IRON 2", 5: "IRON 3",
            6: "BRONZE 1", 7: "BRONZE 2", 8: "BRONZE 3",
            9: "SILVER 1", 10: "SILVER 2", 11: "SILVER 3",
            12: "GOLD 1", 13: "GOLD 2", 14: "GOLD 3",
            15: "PLATINUM 1", 16: "PLATINUM 2", 17: "PLATINUM 3",
            18: "DIAMOND 1", 19: "DIAMOND 2", 20: "DIAMOND 3",
            21: "ASCENDANT 1", 22: "ASCENDANT 2", 23: "ASCENDANT 3",
            24: "IMMORTAL 1", 25: "IMMORTAL 2", 26: "IMMORTAL 3",
            27: "RADIANT"
        }

    def fetch_db(self):
        UI.log("DB", "Đang tải dữ liệu Skins & Buddies...")
        urls = {
            "skins": "https://valorant-api.com/v1/weapons/skins",
            "buddies": "https://valorant-api.com/v1/buddies", 
            "version": "https://valorant-api.com/v1/version"
        }
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future_to_url = {executor.submit(requests.get, url): key for key, url in urls.items()}
            for future in concurrent.futures.as_completed(future_to_url):
                try:
                    key = future_to_url[future]
                    data = future.result().json()['data']
                    if key == "version": self.client_version = data['riotClientVersion']
                    elif key == "skins":
                        for i in data:
                            self.db['skins'][i['uuid']] = i['displayName']
                            if i.get('contentTierUuid'): self.db['skin_tiers'][i['uuid']] = i.get('contentTierUuid')
                            for l in i.get('levels', []): 
                                self.db['levels'][l['uuid']] = i['displayName']
                                if i.get('contentTierUuid'): self.db['skin_tiers'][l['uuid']] = i.get('contentTierUuid')
                    elif key == "buddies":
                        for i in data:
                            self.db['buddies'][i['uuid']] = i['displayName']
                            for l in i.get('levels', []): self.db['buddies'][l['uuid']] = i['displayName']
                except: pass

    def setup_user(self):
        # Decode ID Token để lấy PUUID và Region
        try:
            parts = self.id_token.split('.')
            payload = parts[1] + "=" * ((4 - len(parts[1]) % 4) % 4)
            decoded = json.loads(base64.urlsafe_b64decode(payload).decode('utf-8'))
            self.user_data = decoded
            self.puuid = decoded['sub']
            
            # Detect Region
            pid = decoded.get('pid', '').lower()
            r_tag = decoded.get('r', '').lower()
            if 'na' in pid or 'us' in r_tag: self.region = 'na'
            elif 'eu' in pid or 'eu' in r_tag: self.region = 'eu'
            elif 'kr' in pid: self.region = 'kr'
            else: self.region = 'ap'
            
            return True
        except: return False

    def authenticate_api(self):
        try:
            h = {'Authorization': f'Bearer {self.access_token}', 'Content-Type': 'application/json'}
            r = requests.post('https://entitlements.auth.riotgames.com/api/token/v1', headers=h, json={}, verify=False)
            if r.status_code == 200:
                self.entitlements_token = r.json()['entitlements_token']
                self.headers = {
                    'Authorization': f'Bearer {self.access_token}',
                    'X-Riot-Entitlements-JWT': self.entitlements_token,
                    'X-Riot-ClientVersion': self.client_version,
                    'X-Riot-ClientPlatform': "ew0KCSJwbGF0Zm9ybVR5cGUiOiAiUEMiLA0KCSJwbGF0Zm9ybU9TIjogIldpbmRvd3MiLA0KCSJwbGF0Zm9ybU9TVmVyc2lvbiI6ICIxMC4wLjE5MDQyLjEuMjU2LjY0Yml0IiwNCgkicGxhdGZvcm1DaGlwc2V0IjogIlVua25vd24iDQp9"
                }
                return True
        except: pass
        return False

    def get_details(self):
        # Email verified?
        email_v = str(self.user_data.get('email_verified', False))
        
        # Rank
        curr_rank, peak_rank = "UNRANKED", "UNRANKED"
        try:
            r = requests.get(f"https://pd.{self.region}.a.pvp.net/mmr/v1/players/{self.puuid}", headers=self.headers, verify=False)
            if r.status_code == 200:
                d = r.json()
                latest = d.get('LatestCompetitiveUpdate', {})
                curr_rank = self.RANK_NAMES.get(latest.get('TierAfterUpdate', 0), "UNRANKED")
                # Peak calc
                max_t = 0
                for s in d.get('QueueSkills', {}).get('competitive', {}).get('SeasonalInfoBySeasonID', {}).values():
                    if s.get('CompetitiveTier', 0) > max_t: max_t = s.get('CompetitiveTier')
                peak_rank = self.RANK_NAMES.get(max_t, "UNRANKED")
        except: pass

        # Level & Wallet
        level, vp, rp = 0, 0, 0
        try:
            r = requests.get(f"https://pd.{self.region}.a.pvp.net/account-xp/v1/players/{self.puuid}", headers=self.headers, verify=False)
            if r.status_code == 200: level = r.json().get('Progress', {}).get('Level', 0)
            
            r2 = requests.get(f"https://pd.{self.region}.a.pvp.net/store/v1/wallet/{self.puuid}", headers=self.headers, verify=False)
            if r2.status_code == 200:
                bal = r2.json().get('Balances', {})
                vp = bal.get("85ad13f7-3d1b-5128-9eb2-7cd8ee0b5741", 0)
                rp = bal.get("e9d24f53-8edc-4610-ae45-313723973137", 0)
        except: pass
        
        return email_v, curr_rank, peak_rank, level, vp, rp

    def get_inventory_data(self):
        skins_map = {v: [] for v in self.TIER_MAP.values()}
        skins_map[f"{Fore.WHITE}STANDARD"] = []
        buddies_count = 0
        
        # Skins
        try:
            r = requests.get(f"https://pd.{self.region}.a.pvp.net/store/v1/entitlements/{self.puuid}/{self.ITEM_TYPES['skins']}", headers=self.headers, verify=False)
            if r.status_code == 200:
                for i in r.json().get('Entitlements', []):
                    name = self.db['levels'].get(i['ItemID']) or self.db['skins'].get(i['ItemID'])
                    if name and "Standard" not in name and name != "Melee":
                        tier_uuid = self.db['skin_tiers'].get(i['ItemID']) or self.db['skin_tiers'].get(self.db.get('levels', {}).get(i['ItemID'], ""))
                        tier_name = self.TIER_MAP.get(tier_uuid, f"{Fore.WHITE}STANDARD")
                        if name not in skins_map[tier_name]: skins_map[tier_name].append(name)
        except: pass

        # Buddies
        try:
            r = requests.get(f"https://pd.{self.region}.a.pvp.net/store/v1/entitlements/{self.puuid}/{self.ITEM_TYPES['buddies']}", headers=self.headers, verify=False)
            if r.status_code == 200: buddies_count = len(r.json().get('Entitlements', []))
        except: pass
        
        return skins_map, buddies_count

    def scan(self):
        self.fetch_db()
        if not self.setup_user(): return
        if not self.authenticate_api(): return
        
        UI.log("API", "Đang lấy thông tin tài khoản...")
        email_v, curr_rank, peak_rank, level, vp, rp = self.get_details()
        skins_map, buddies_count = self.get_inventory_data()
        total_skins = sum(len(v) for v in skins_map.values())

        # ==================== DISPLAY UI ====================
        print("\n" + Fore.WHITE + "┌" + "─" * 58 + "┐")
        print(f"│  {Fore.MAGENTA + Style.BRIGHT}VALORANT ACCOUNT CARD{Fore.WHITE}                             │")
        print("├" + "─" * 58 + "┤")
        
        riot_id = f"{self.user_data.get('acct', {}).get('game_name', 'Unknown')}#{self.user_data.get('acct', {}).get('tag_line', '')}"
        
        UI.info("Riot ID", riot_id)
        UI.info("Region", self.region.upper())
        UI.info("Level", level)
        print(f"{Fore.CYAN}│ {Fore.WHITE}{'Email':<12} : {Fore.YELLOW}{self.real_email}{Fore.RESET}")
        print(f"{Fore.CYAN}│ {Fore.WHITE}{'Verified':<12} : {email_v}{Fore.RESET}")
        print("├" + "─" * 58 + "┤")
        UI.info("Rank", f"{curr_rank} (Peak: {peak_rank})")
        print(f"{Fore.CYAN}│ {Fore.WHITE}{'Balance':<12} : {Fore.RED}{vp} VP {Fore.WHITE}| {Fore.WHITE}{rp} RP{Fore.RESET}")
        print("├" + "─" * 58 + "┤")
        print(f"{Fore.CYAN}│ {Fore.WHITE}INVENTORY SUMMARY ({total_skins} Skins | {buddies_count} Buddies){Fore.RESET}")
        
        for tier, items in skins_map.items():
            if items:
                print(f"│   {tier}: {Fore.RESET}{len(items)}")
                # Uncomment dòng dưới nếu muốn in tên từng skin (sẽ làm UI dài hơn)
                # for s in sorted(items): print(f"│     - {s}")

        print(Fore.WHITE + "└" + "─" * 58 + "┘")

# ==============================================================================
# MAIN EXECUTION
# ==============================================================================
if __name__ == "__main__":
    UI.banner()
    
    u = input(f"{Fore.YELLOW}[?] Username: {Fore.RESET}").strip()
    p = input(f"{Fore.YELLOW}[?] Password: {Fore.RESET}").strip()

    if not u or not p:
        print("Vui lòng nhập đủ thông tin.")
        sys.exit()

    # Step 1: Auth & Get Email
    auth = RiotAuth()
    if auth.login_and_get_token(u, p):
        # Step 2: Check API
        checker = ValoChecker(auth.access_token, auth.id_token, auth.real_email)
        checker.scan()
    
    input(f"\n{Fore.WHITE}Nhấn Enter để thoát...")