using System.Collections.Generic;

namespace ValorantGodChecker.Models
{
    // Chứa thông tin Token sau khi đăng nhập thành công
    public class AuthTokens
    {
        public string AccessToken { get; set; }
        public string IdToken { get; set; }
        public string EntitlementsToken { get; set; }
        public string Puuid { get; set; }
        public string Region { get; set; }
        public string Email { get; set; }
        public bool IsVerified { get; set; }
    }

    // Chứa thông tin account sau khi check xong (Rank, Skin, VP...)
    public class AccountInfo
    {
        public string RiotId { get; set; }
        public int Level { get; set; }
        public string Rank { get; set; }
        public string PeakRank { get; set; }
        public int VP { get; set; }
        public int RP { get; set; }
        // Key: Tên dòng skin (Premium, Ultra...), Value: List tên súng
        public Dictionary<string, List<string>> SkinsByTier { get; set; } = new();
        public int BuddyCount { get; set; }
    }
}