using System.IdentityModel.Tokens.Jwt;
using System.Security.Claims;
using System.Text;
using GymMembers.Models;
using Microsoft.IdentityModel.Tokens;

namespace GymMembers.Services;

public class TokenService
{
    private readonly IConfiguration _settings;

    public TokenService(IConfiguration settings)
    {
        _settings = settings;
    }

    public string CreateToken(Member member)
    {
        var claims = new[]
        {
            new Claim(ClaimTypes.NameIdentifier, member.Id.ToString()),
            new Claim(ClaimTypes.Role, member.IsTrainer ? "Trainer" : "Member"),
        };
        var key = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(_settings["Jwt:Key"]!));
        var token = new JwtSecurityToken(
            claims: claims,
            expires: DateTime.UtcNow.AddDays(7),
            signingCredentials: new SigningCredentials(key, SecurityAlgorithms.HmacSha256));
        return new JwtSecurityTokenHandler().WriteToken(token);
    }
}
