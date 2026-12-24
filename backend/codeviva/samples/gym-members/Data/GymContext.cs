using GymMembers.Models;
using Microsoft.EntityFrameworkCore;

namespace GymMembers.Data;

public class GymContext : DbContext
{
    public GymContext(DbContextOptions<GymContext> options) : base(options)
    {
    }

    public DbSet<Member> Members => Set<Member>();
    public DbSet<Visit> Visits => Set<Visit>();

    protected override void OnModelCreating(ModelBuilder model)
    {
        model.Entity<Member>().HasIndex(member => member.Phone).IsUnique();
    }
}
