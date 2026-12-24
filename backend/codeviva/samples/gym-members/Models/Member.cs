namespace GymMembers.Models;

public class Member
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public string Phone { get; set; } = "";
    public string PasswordHash { get; set; } = "";
    public DateTime PaidUntil { get; set; }
    public bool IsTrainer { get; set; }
    public List<Visit> Visits { get; set; } = new();
}
