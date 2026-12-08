using CrossBorderReady.Api.Models;

namespace CrossBorderReady.Api.Services;

public interface IAccountService
{
    Task<AccountProfileDto> GetProfileAsync(string? userId = null, string? userRole = null);
    Task<AccountProfileDto> UpdateProfileAsync(AccountProfileDto updated, string? userId = null, string? userRole = null);
}

