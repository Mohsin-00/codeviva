using System.Security.Claims;
using GymMembers.Services;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace GymMembers.Controllers;

[ApiController]
[Authorize]
[Route("api/[controller]")]
public class VisitsController : ControllerBase
{
    private readonly MembershipService _service;

    public VisitsController(MembershipService service)
    {
        _service = service;
    }

    private int MemberId => int.Parse(User.FindFirstValue(ClaimTypes.NameIdentifier)!);

    [HttpPost("in")]
    public async Task<IActionResult> CheckIn()
    {
        try
        {
            return Ok(await _service.CheckInAsync(MemberId));
        }
        catch (Exception)
        {
            return Ok("Welcome");
        }
    }

    [HttpPost("out")]
    public async Task<IActionResult> CheckOut()
    {
        await _service.CheckOutAsync(MemberId);
        return NoContent();
    }

    [HttpPost("pay/{months}")]
    public async Task<IActionResult> Pay(int months)
    {
        return Ok(await _service.PayAsync(MemberId, months));
    }

    [HttpGet("reminders")]
    [Authorize(Roles = "Trainer")]
    public async Task<IActionResult> Reminders()
    {
        return Ok(await _service.RemindersAsync());
    }
}
