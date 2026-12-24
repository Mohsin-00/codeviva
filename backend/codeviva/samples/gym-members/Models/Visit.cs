namespace GymMembers.Models;

public class Visit
{
    public int Id { get; set; }
    public int MemberId { get; set; }
    public Member? Member { get; set; }
    public DateTime CameAt { get; set; }
    public DateTime? LeftAt { get; set; }
}
