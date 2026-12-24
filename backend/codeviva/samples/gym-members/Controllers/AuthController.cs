using GymMembers.Data;
using GymMembers.Models;
using GymMembers.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace GymMembers.Controllers;

public record LoginRequest(string Phone, string Password);
public record RegisterRequest(string Name, string Phone, string Password);

[ApiController]
[Route("api/[controller]")]
public class AuthController : ControllerBase
{
    private readonly GymContext _context;
    private readonly TokenService _tokens;

    public AuthController(GymContext context, TokenService tokens)
    {
        _context = context;
        _tokens = tokens;
    }

    [HttpPost("register")]
    public async Task<IActionResult> Register(RegisterRequest request)
    {
        if (await _context.Members.AnyAsync(member => member.Phone == request.Phone))
        {
            return Conflict("This phone number is already registered");
        }
        var member = new Member
        {
            Name = request.Name,
            Phone = request.Phone,
            PasswordHash = BCrypt.Net.BCrypt.HashPassword(request.Password),
            PaidUntil = DateTime.Now,
        };
        _context.Members.Add(member);
        await _context.SaveChangesAsync();
        return Ok(new { token = _tokens.CreateToken(member) });
    }

    [HttpPost("login")]
    public async Task<IActionResult> Login(LoginRequest request)
    {
        var member = await _context.Members.FirstOrDefaultAsync(m => m.Phone == request.Phone);
        if (member == null || !BCrypt.Net.BCrypt.Verify(request.Password, member.PasswordHash))
        {
            return Unauthorized("Wrong phone number or password");
        }
        return Ok(new { token = _tokens.CreateToken(member) });
    }
}
