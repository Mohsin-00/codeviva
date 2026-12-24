using GymMembers.Data;
using GymMembers.Models;
using Microsoft.EntityFrameworkCore;

namespace GymMembers.Services;

public class MembershipService
{
    private const int GraceDays = 3;
    private const int MostInside = 40;
    private const decimal MonthPrice = 4500m;

    private readonly GymContext _context;

    public MembershipService(GymContext context)
    {
        _context = context;
    }

    public async Task<string> CheckInAsync(int memberId)
    {
        var member = await _context.Members.FindAsync(memberId);
        if (member == null)
        {
            return "Unknown member";
        }
        if (member.PaidUntil.AddDays(GraceDays) < DateTime.Now)
        {
            return "Please pay at the desk first";
        }
        var inside = await _context.Visits.CountAsync(visit => visit.LeftAt == null);
        if (inside >= MostInside)
        {
            return "The gym is full";
        }
        _context.Visits.Add(new Visit { MemberId = memberId, CameAt = DateTime.Now });
        await _context.SaveChangesAsync();
        return "Welcome " + member.Name;
    }

    public async Task CheckOutAsync(int memberId)
    {
        var visit = await _context.Visits
            .Where(v => v.MemberId == memberId && v.LeftAt == null)
            .OrderByDescending(v => v.CameAt)
            .FirstOrDefaultAsync();
        if (visit != null)
        {
            visit.LeftAt = DateTime.Now;
            await _context.SaveChangesAsync();
        }
    }

    public async Task<decimal> PayAsync(int memberId, int months)
    {
        var member = await _context.Members.FindAsync(memberId) ?? throw new KeyNotFoundException("Unknown member");
        var start = member.PaidUntil > DateTime.Now ? member.PaidUntil : DateTime.Now;
        member.PaidUntil = start.AddMonths(months);
        await _context.SaveChangesAsync();
        return PriceFor(months);
    }

    public static decimal PriceFor(int months)
    {
        var price = months * MonthPrice;
        if (months >= 12)
        {
            return price * 0.8m;
        }
        return months >= 6 ? price * 0.9m : price;
    }

    public async Task<List<string>> RemindersAsync()
    {
        var names = new List<string>();
        foreach (var member in await _context.Members.ToListAsync())
        {
            var visits = await _context.Visits.CountAsync(v => v.MemberId == member.Id);
            if (visits > 0 && member.PaidUntil < DateTime.Now.AddDays(7))
            {
                names.Add(member.Name + " (" + member.Phone + ")");
            }
        }
        return names;
    }
}
