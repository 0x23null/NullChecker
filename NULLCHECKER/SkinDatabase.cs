using System;
using System.Collections.Concurrent;
using System.Net.Http;
using System.Net.Http.Json;
using System.Text.Json;
using System.Threading.Tasks;

namespace ValorantGodChecker.Core
{
    public static class SkinDatabase
    {
        // ConcurrentDictionary giúp đọc dữ liệu từ nhiều luồng an toàn (Thread-safe)
        public static ConcurrentDictionary<string, string> SkinNames = new();
        public static ConcurrentDictionary<string, string> SkinTiers = new();
        public static string ClientVersion = "release-09.11-shipping-15-2989129"; // Fallback version

        private static readonly HttpClient _http = new HttpClient();

        public static async Task InitializeAsync()
        {
            Console.WriteLine("[DB] Loading static assets (Skins & Version)...");
            try
            {
                var t1 = LoadSkins();
                var t2 = LoadVersion();
                await Task.WhenAll(t1, t2);
                Console.WriteLine($"[DB] Loaded {SkinNames.Count} items successfully.");
            }
            catch (Exception ex)
            {
                Console.WriteLine($"[DB] Error loading assets: {ex.Message}");
            }
        }

        private static async Task LoadVersion()
        {
            try
            {
                var json = await _http.GetFromJsonAsync<JsonElement>("https://valorant-api.com/v1/version");
                ClientVersion = json.GetProperty("data").GetProperty("riotClientVersion").GetString();
            }
            catch { /* Dùng version mặc định nếu lỗi */ }
        }

        private static async Task LoadSkins()
        {
            var json = await _http.GetFromJsonAsync<JsonElement>("https://valorant-api.com/v1/weapons/skins");
            foreach (var item in json.GetProperty("data").EnumerateArray())
            {
                string uuid = item.GetProperty("uuid").GetString();
                string name = item.GetProperty("displayName").GetString();
                string tier = item.TryGetProperty("contentTierUuid", out var t) ? t.GetString() : "";

                SkinNames.TryAdd(uuid, name);
                if (!string.IsNullOrEmpty(tier)) SkinTiers.TryAdd(uuid, tier);

                if (item.TryGetProperty("levels", out var levels))
                {
                    foreach (var level in levels.EnumerateArray())
                    {
                        string lUuid = level.GetProperty("uuid").GetString();
                        SkinNames.TryAdd(lUuid, name);
                        if (!string.IsNullOrEmpty(tier)) SkinTiers.TryAdd(lUuid, tier);
                    }
                }
            }
        }
    }
}