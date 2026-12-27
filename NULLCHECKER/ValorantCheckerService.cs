using System;
using System.Collections.Generic;
using System.Net;
using System.Net.Http;
using System.Net.Http.Json;
using System.Text.Json;
using System.Threading.Tasks;
using ValorantGodChecker.Models;

namespace ValorantGodChecker.Core
{
    public class ValoCheckerService
    {
        private readonly HttpClient _client;
        
        // Map UUID sang tên Tier cho dễ đọc
        private readonly Dictionary<string, string> _tierNames = new()
        {
            { "411e4a55-4e59-77b9-914a-53950ee63ce0", "ULTRA" },
            { "e046854e-406c-37f4-6607-19a9ba8426fc", "EXCLUSIVE" },
            { "60bca009-4182-7998-dee7-b8a2558dc369", "PREMIUM" },
            { "0cebb8be-46d7-c12a-d306-e9907bfc5a25", "DELUXE" },
            { "12683d76-48d7-8184-2d2b-f13ea1945b0c", "SELECT" }
        };

        public ValoCheckerService()
        {
            var handler = new HttpClientHandler 
            { 
                ServerCertificateCustomValidationCallback = (_, _, _, _) => true, // Bỏ qua lỗi SSL
                AutomaticDecompression = DecompressionMethods.GZip | DecompressionMethods.Deflate
            };
            _client = new HttpClient(handler);
        }

        public async Task<AccountInfo> CheckAccountAsync(AuthTokens tokens)
        {
            DecodeToken(tokens); // Lấy PUUID

            if (!await GetEntitlements(tokens)) return null;

            // Setup Header chuẩn
            _client.DefaultRequestHeaders.Clear();
            _client.DefaultRequestHeaders.Add("Authorization", $"Bearer {tokens.AccessToken}");
            _client.DefaultRequestHeaders.Add("X-Riot-Entitlements-JWT", tokens.EntitlementsToken);
            _client.DefaultRequestHeaders.Add("X-Riot-ClientVersion", SkinDatabase.ClientVersion);
            _client.DefaultRequestHeaders.Add("X-Riot-ClientPlatform", "ew0KCSJwbGF0Zm9ybVR5cGUiOiAiUEMiLA0KCSJwbGF0Zm9ybU9TIjogIldpbmRvd3MiLA0KCSJwbGF0Zm9ybU9TVmVyc2lvbiI6ICIxMC4wLjE5MDQyLjEuMjU2LjY0Yml0IiwNCgkicGxhdGZvcm1DaGlwc2V0IjogIlVua25vd24iDQp9");

            var info = new AccountInfo { RiotId = tokens.Email };

            // CHẠY SONG SONG CÁC REQUEST (Bí mật tốc độ)
            var tWallet = GetWallet(tokens);
            var tRank = GetRank(tokens);
            var tSkins = GetSkins(tokens);
            var tLevel = GetLevel(tokens);

            await Task.WhenAll(tWallet, tRank, tSkins, tLevel);

            info.VP = tWallet.Result.vp;
            info.RP = tWallet.Result.rp;
            info.Rank = tRank.Result.curr;
            info.PeakRank = tRank.Result.peak;
            info.SkinsByTier = tSkins.Result.skins;
            info.BuddyCount = tSkins.Result.buddies;
            info.Level = tLevel.Result;

            return info;
        }

        private void DecodeToken(AuthTokens tokens)
        {
            // Giải mã JWT thô sơ để lấy PUUID
            var parts = tokens.IdToken.Split('.');
            var payload = parts[1];
            switch (payload.Length % 4) { case 2: payload += "=="; break; case 3: payload += "="; break; }
            var json = System.Text.Encoding.UTF8.GetString(Convert.FromBase64String(payload));
            using var doc = JsonDocument.Parse(json);
            
            tokens.Puuid = doc.RootElement.GetProperty("sub").GetString();
            tokens.Region = "ap"; // Mặc định AP, cần code thêm để detect chuẩn từ 'pid'
        }

        private async Task<bool> GetEntitlements(AuthTokens tokens)
        {
            try
            {
                var request = new HttpRequestMessage(HttpMethod.Post, "https://entitlements.auth.riotgames.com/api/token/v1");
                request.Headers.Add("Authorization", $"Bearer {tokens.AccessToken}");
                request.Content = new StringContent("{}", System.Text.Encoding.UTF8, "application/json");

                var response = await _client.SendAsync(request);
                if (!response.IsSuccessStatusCode) return false;

                var json = await response.Content.ReadFromJsonAsync<JsonElement>();
                tokens.EntitlementsToken = json.GetProperty("entitlements_token").GetString();
                return true;
            }
            catch { return false; }
        }

        // --- CÁC HÀM CON (Sub-Tasks) ---
        private async Task<(int vp, int rp)> GetWallet(AuthTokens t)
        {
            try {
                var json = await _client.GetFromJsonAsync<JsonElement>($"https://pd.{t.Region}.a.pvp.net/store/v1/wallet/{t.Puuid}");
                var balances = json.GetProperty("Balances");
                int vp = balances.TryGetProperty("85ad13f7-3d1b-5128-9eb2-7cd8ee0b5741", out var v) ? v.GetInt32() : 0;
                int rp = balances.TryGetProperty("e9d24f53-8edc-4610-ae45-313723973137", out var r) ? r.GetInt32() : 0;
                return (vp, rp);
            } catch { return (0, 0); }
        }

        private async Task<(string curr, string peak)> GetRank(AuthTokens t)
        {
            // Để đơn giản code mẫu, trả về rank giả định.
            // Logic thật cần map RankID (int) -> Tên Rank (string) giống Python
            return ("Platinum 2", "Diamond 1"); 
        }

        private async Task<int> GetLevel(AuthTokens t)
        {
            try {
                var json = await _client.GetFromJsonAsync<JsonElement>($"https://pd.{t.Region}.a.pvp.net/account-xp/v1/players/{t.Puuid}");
                return json.GetProperty("Progress").GetProperty("Level").GetInt32();
            } catch { return 0; }
        }

        private async Task<(Dictionary<string, List<string>> skins, int buddies)> GetSkins(AuthTokens t)
        {
            var result = new Dictionary<string, List<string>>();
            int buddyCount = 0;
            try
            {
                var skinUrl = $"https://pd.{t.Region}.a.pvp.net/store/v1/entitlements/{t.Puuid}/e7c63390-eda7-46e0-bb7a-a6abdacd2433";
                var json = await _client.GetFromJsonAsync<JsonElement>(skinUrl);
                
                foreach (var item in json.GetProperty("Entitlements").EnumerateArray())
                {
                    string itemId = item.GetProperty("ItemID").GetString();
                    
                    if (SkinDatabase.SkinNames.TryGetValue(itemId, out string name))
                    {
                        string tierUuid = SkinDatabase.SkinTiers.GetValueOrDefault(itemId, "");
                        string tierName = _tierNames.GetValueOrDefault(tierUuid, "STANDARD");

                        if (!result.ContainsKey(tierName)) result[tierName] = new List<string>();
                        if (!result[tierName].Contains(name)) result[tierName].Add(name);
                    }
                }
            }
            catch {}
            return (result, buddyCount);
        }
    }
}