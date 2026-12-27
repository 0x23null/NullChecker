using System;
using OpenQA.Selenium;
using OpenQA.Selenium.Edge; // <--- Đổi namespace từ Chrome sang Edge
using OpenQA.Selenium.Support.UI;
using ValorantGodChecker.Models;

namespace ValorantGodChecker.Core
{
    public class RiotAuthService
    {
        public AuthTokens Login(string username, string password)
        {
            // Đổi ChromeOptions -> EdgeOptions
            var options = new EdgeOptions();
            
            // --- CẤU HÌNH STEALTH CHO EDGE ---
            // Edge cũng dùng nhân Chromium nên các cờ này vẫn hoạt động tốt
            options.AddExcludedArgument("enable-automation");
            options.AddAdditionalOption("useAutomationExtension", false);
            options.AddArgument("--disable-blink-features=AutomationControlled");
            
            // Fake User-Agent xịn
            options.AddArgument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0");

            // Tắt Headless để bạn debug (Khi nào chạy ngon thì bỏ comment dòng dưới)
            // options.AddArgument("--headless"); 
            
            options.AddArgument("--no-sandbox");
            options.AddArgument("--disable-gpu");
            options.AddArgument("--ignore-certificate-errors");
            options.AddArgument("--guest"); // Chạy chế độ khách để không dính profile cũ

            // Khởi tạo EdgeDriver thay vì ChromeDriver
            using (var driver = new EdgeDriver(options))
            {
                try
                {
                    // Hack biến navigator.webdriver y hệt Chrome
                    IJavaScriptExecutor js = (IJavaScriptExecutor)driver;
                    driver.ExecuteCdpCommand("Page.addScriptToEvaluateOnNewDocument", new System.Collections.Generic.Dictionary<string, object>
                    {
                        { "source", "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})" }
                    });

                    driver.Manage().Timeouts().ImplicitWait = TimeSpan.FromSeconds(10);
                    
                    // --- BẮT ĐẦU LOGIN ---
                    Console.WriteLine($"[DEBUG] Edge đang mở cho: {username}");
                    driver.Navigate().GoToUrl("https://support-leagueoflegends.riotgames.com/login");

                    var wait = new WebDriverWait(driver, TimeSpan.FromSeconds(30));
                    wait.Until(d => d.FindElement(By.Name("username")).Displayed);

                    driver.FindElement(By.Name("username")).SendKeys(username);
                    Thread.Sleep(300); 
                    driver.FindElement(By.Name("password")).SendKeys(password);
                    Thread.Sleep(300);
                    
                    var btn = driver.FindElement(By.CssSelector("button[title='Sign In']")) ?? 
                              driver.FindElement(By.CssSelector("button[type='submit']"));
                    btn.Click();

                    // --- CHỜ URL ĐỔI ---
                    // Chờ URL không còn chứa chữ "login"
                    wait.Until(d => !d.Url.Contains("login") && !d.Url.Contains("auth.riotgames.com"));

                    // 2. Lấy Email
                    string email = ExtractEmail(driver.PageSource);

                    // 3. Redirect lấy Token
                    string authUrl = "https://auth.riotgames.com/authorize?redirect_uri=http://localhost/redirect&client_id=riot-client&response_type=token%20id_token&nonce=1&scope=openid%20link%20ban%20lol_region%20account%20email%20phone";
                    driver.Navigate().GoToUrl(authUrl);

                    wait.Until(d => d.Url.Contains("access_token="));
                    
                    var tokens = ParseFragment(driver.Url);
                    tokens.Email = email;
                    
                    return tokens;
                }
                catch (Exception ex)
                {
                    // Nếu lỗi, in ra URL hiện tại để biết đang kẹt ở đâu
                    try { Console.WriteLine($"[EDGE ERROR] Kẹt tại: {driver.Url}"); } catch {}
                    Console.WriteLine($"[EXCEPTION] {ex.Message}");
                    return null;
                }
            }
        }

        // ... (Giữ nguyên các hàm ExtractEmail và ParseFragment cũ) ...
        private string ExtractEmail(string html)
        {
            var match = System.Text.RegularExpressions.Regex.Match(html, @"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}");
            return match.Success ? match.Value : "Unknown";
        }

        private AuthTokens ParseFragment(string url)
        {
            var uri = new Uri(url);
            var query = System.Web.HttpUtility.ParseQueryString(uri.Fragment.TrimStart('#'));
            return new AuthTokens
            {
                AccessToken = query["access_token"],
                IdToken = query["id_token"]
            };
        }
    }
}