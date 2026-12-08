using CrossBorderReady.Api.Data;
using CrossBorderReady.Api.Models;
using Microsoft.Data.Sqlite;

namespace CrossBorderReady.Api.Services;

public class AccountService : IAccountService
{
    private readonly ILogger<AccountService> _logger;
    private readonly IShipmentService _shipmentService;
    private ValidationPreferencesDto _preferences = new()
    {
        ValidationStrictness = "Standard",
        AutoValidateOnUpload = true,
        HighlightMissingFields = true,
        FlagValueCurrencyMismatches = true,
        CheckHsCodeOriginConsistency = true,
        ShowAiExplanations = true,
        DefaultReportFormat = "PDF"
    };

    public AccountService(ILogger<AccountService> logger, IShipmentService shipmentService)
    {
        _logger = logger;
        _shipmentService = shipmentService;
    }

    private static bool IsAdminUser(string? userId, string? userRole)
    {
        return string.Equals(userId, "user-2", StringComparison.OrdinalIgnoreCase) ||
               (!string.IsNullOrWhiteSpace(userRole) && userRole.Contains("Admin", StringComparison.OrdinalIgnoreCase));
    }

    public async Task<AccountProfileDto> GetProfileAsync(string? userId = null, string? userRole = null)
    {
        bool isAdmin = IsAdminUser(userId, userRole);
        string resolvedUserId = userId ?? "";
        string fullName = "";
        string email = "";
        string jobTitle = "";
        string resolvedRole = userRole ?? "";
        string phoneNumber = "";
        string preferredLanguage = "English (United States)";
        string timeZone = "(GMT+00:00) London";

        if (isAdmin)
        {
            // Fetch Admin profile strictly from separate crossborder_admin.db
            using var adminConn = new SqliteConnection(DatabaseInitializer.AdminConnectionString);
            await adminConn.OpenAsync();
            using var adminCmd = adminConn.CreateCommand();
            adminCmd.CommandText = !string.IsNullOrWhiteSpace(userId)
                ? "SELECT Id, FullName, Email, JobTitle, Role, PhoneNumber, PreferredLanguage, TimeZone FROM AdminAccounts WHERE LOWER(Id) = LOWER(@UserId) LIMIT 1"
                : "SELECT Id, FullName, Email, JobTitle, Role, PhoneNumber, PreferredLanguage, TimeZone FROM AdminAccounts LIMIT 1";
            if (!string.IsNullOrWhiteSpace(userId))
                adminCmd.Parameters.AddWithValue("@UserId", userId.Trim());

            using var reader = await adminCmd.ExecuteReaderAsync();
            if (await reader.ReadAsync())
            {
                resolvedUserId = reader.IsDBNull(0) ? resolvedUserId : reader.GetString(0);
                fullName = reader.IsDBNull(1) ? "" : reader.GetString(1);
                email = reader.IsDBNull(2) ? "" : reader.GetString(2);
                jobTitle = reader.IsDBNull(3) ? "" : reader.GetString(3);
                resolvedRole = reader.IsDBNull(4) ? resolvedRole : reader.GetString(4);
                phoneNumber = reader.IsDBNull(5) ? "" : reader.GetString(5);
                preferredLanguage = reader.IsDBNull(6) || string.IsNullOrWhiteSpace(reader.GetString(6)) ? "English (United States)" : reader.GetString(6);
                timeZone = reader.IsDBNull(7) || string.IsNullOrWhiteSpace(reader.GetString(7)) ? "(GMT+00:00) London" : reader.GetString(7);
            }

            var (invoicesCheckedA, errorsFixedA, reportsSubmittedA) = await _shipmentService.GetActivityStatsAsync(resolvedUserId, resolvedRole);
            var adminPersonal = new PersonalInfoDto
            {
                FullName = fullName,
                Email = email,
                PhoneNumber = phoneNumber,
                JobTitle = jobTitle,
                PreferredLanguage = preferredLanguage,
                TimeZone = timeZone,
                AvatarUrl = null,
                InvoicesChecked = invoicesCheckedA,
                ErrorsFixed = errorsFixedA,
                ReportsSubmitted = reportsSubmittedA
            };
            return new AccountProfileDto(adminPersonal, new CompanyShipperDetailsDto(), _preferences);
        }

        // Non-admin Users: Fetch from crossborder_users.db
        using var connection = new SqliteConnection(DatabaseInitializer.UsersConnectionString);
        await connection.OpenAsync();

        using var userCmd = connection.CreateCommand();
        if (!string.IsNullOrWhiteSpace(userId))
        {
            userCmd.CommandText = "SELECT Id, FullName, Email, JobTitle, Role, PhoneNumber, PreferredLanguage, TimeZone FROM Users WHERE LOWER(Id) = LOWER(@UserId) LIMIT 1";
            userCmd.Parameters.AddWithValue("@UserId", userId.Trim());
        }
        else
        {
            userCmd.CommandText = "SELECT Id, FullName, Email, JobTitle, Role, PhoneNumber, PreferredLanguage, TimeZone FROM Users LIMIT 1";
        }

        using (var reader = await userCmd.ExecuteReaderAsync())
        {
            if (await reader.ReadAsync())
            {
                resolvedUserId = reader.IsDBNull(0) ? resolvedUserId : reader.GetString(0);
                fullName = reader.IsDBNull(1) ? "" : reader.GetString(1);
                email = reader.IsDBNull(2) ? "" : reader.GetString(2);
                jobTitle = reader.IsDBNull(3) ? "" : reader.GetString(3);
                resolvedRole = reader.IsDBNull(4) ? resolvedRole : reader.GetString(4);
                phoneNumber = reader.IsDBNull(5) ? "" : reader.GetString(5);
                preferredLanguage = reader.IsDBNull(6) || string.IsNullOrWhiteSpace(reader.GetString(6)) ? "English (United States)" : reader.GetString(6);
                timeZone = reader.IsDBNull(7) || string.IsNullOrWhiteSpace(reader.GetString(7)) ? "(GMT+00:00) London" : reader.GetString(7);
            }
        }

        var (invoicesChecked, errorsFixed, reportsSubmitted) = await _shipmentService.GetActivityStatsAsync(resolvedUserId, resolvedRole);

        var personalInfo = new PersonalInfoDto
        {
            FullName = fullName,
            Email = email,
            PhoneNumber = phoneNumber,
            JobTitle = jobTitle,
            PreferredLanguage = preferredLanguage,
            TimeZone = timeZone,
            AvatarUrl = null,
            InvoicesChecked = invoicesChecked,
            ErrorsFixed = errorsFixed,
            ReportsSubmitted = reportsSubmitted
        };

        CompanyShipperDetailsDto companyDetails = new();
        using var shipperCmd = connection.CreateCommand();
        shipperCmd.CommandText = @"
            SELECT CompanyName, BrokerAccountNumber, CompanyAddress, Country, EoriNumber, Ein, IecGstNumber,
                   DefaultShipperName, DefaultShipperContact, DefaultCurrency, DefaultIncoterms, DefaultCountryOfOrigin
            FROM ShipperProfiles
            WHERE LOWER(UserId) = LOWER(@UserId) OR LOWER(Id) = LOWER(@ProfileId)
            LIMIT 1";
        shipperCmd.Parameters.AddWithValue("@UserId", resolvedUserId);
        shipperCmd.Parameters.AddWithValue("@ProfileId", $"profile-{resolvedUserId}");

        using (var reader = await shipperCmd.ExecuteReaderAsync())
        {
            if (await reader.ReadAsync())
            {
                companyDetails = new CompanyShipperDetailsDto
                {
                    CompanyName = reader.IsDBNull(0) ? "" : reader.GetString(0),
                    BrokerAccountNumber = reader.IsDBNull(1) ? "" : reader.GetString(1),
                    CompanyAddress = reader.IsDBNull(2) ? "" : reader.GetString(2),
                    Country = reader.IsDBNull(3) ? "" : reader.GetString(3),
                    EoriNumber = reader.IsDBNull(4) ? "" : reader.GetString(4),
                    Ein = reader.IsDBNull(5) ? "" : reader.GetString(5),
                    IecGstNumber = reader.IsDBNull(6) ? "" : reader.GetString(6),
                    DefaultShipperName = reader.IsDBNull(7) ? "" : reader.GetString(7),
                    DefaultShipperContact = reader.IsDBNull(8) ? "" : reader.GetString(8),
                    DefaultCurrency = reader.IsDBNull(9) ? "USD" : reader.GetString(9),
                    DefaultIncoterms = reader.IsDBNull(10) ? "FOB" : reader.GetString(10),
                    DefaultCountryOfOrigin = reader.IsDBNull(11) ? "" : reader.GetString(11)
                };
            }
        }

        return new AccountProfileDto(personalInfo, companyDetails, _preferences);
    }

    public async Task<AccountProfileDto> UpdateProfileAsync(AccountProfileDto updated, string? userId = null, string? userRole = null)
    {
        bool isAdmin = IsAdminUser(userId, userRole);

        if (updated.PersonalInfo != null)
        {
            if (isAdmin)
            {
                using var adminConn = new SqliteConnection(DatabaseInitializer.AdminConnectionString);
                await adminConn.OpenAsync();
                using var adminCmd = adminConn.CreateCommand();
                if (!string.IsNullOrWhiteSpace(userId))
                {
                    adminCmd.CommandText = @"
                        UPDATE AdminAccounts
                        SET FullName = @FullName,
                            JobTitle = @JobTitle,
                            PhoneNumber = @PhoneNumber,
                            PreferredLanguage = @PreferredLanguage,
                            TimeZone = @TimeZone
                        WHERE LOWER(Id) = LOWER(@UserId);
                    ";
                    adminCmd.Parameters.AddWithValue("@UserId", userId.Trim());
                }
                else
                {
                    adminCmd.CommandText = @"
                        UPDATE AdminAccounts
                        SET FullName = @FullName,
                            JobTitle = @JobTitle,
                            PhoneNumber = @PhoneNumber,
                            PreferredLanguage = @PreferredLanguage,
                            TimeZone = @TimeZone
                        WHERE Id = (SELECT Id FROM AdminAccounts LIMIT 1);
                    ";
                }
                adminCmd.Parameters.AddWithValue("@FullName", updated.PersonalInfo.FullName ?? "");
                adminCmd.Parameters.AddWithValue("@JobTitle", updated.PersonalInfo.JobTitle ?? "");
                adminCmd.Parameters.AddWithValue("@PhoneNumber", updated.PersonalInfo.PhoneNumber ?? "");
                adminCmd.Parameters.AddWithValue("@PreferredLanguage", updated.PersonalInfo.PreferredLanguage ?? "English (United States)");
                adminCmd.Parameters.AddWithValue("@TimeZone", updated.PersonalInfo.TimeZone ?? "(GMT+00:00) London");
                await adminCmd.ExecuteNonQueryAsync();
            }
            else
            {
                using var connection = new SqliteConnection(DatabaseInitializer.UsersConnectionString);
                await connection.OpenAsync();
                using var userCmd = connection.CreateCommand();
                if (!string.IsNullOrWhiteSpace(userId))
                {
                    userCmd.CommandText = @"
                        UPDATE Users
                        SET FullName = @FullName,
                            JobTitle = @JobTitle,
                            PhoneNumber = @PhoneNumber,
                            PreferredLanguage = @PreferredLanguage,
                            TimeZone = @TimeZone
                        WHERE LOWER(Id) = LOWER(@UserId);
                    ";
                    userCmd.Parameters.AddWithValue("@UserId", userId.Trim());
                }
                else
                {
                    userCmd.CommandText = @"
                        UPDATE Users
                        SET FullName = @FullName,
                            JobTitle = @JobTitle,
                            PhoneNumber = @PhoneNumber,
                            PreferredLanguage = @PreferredLanguage,
                            TimeZone = @TimeZone
                        WHERE Id = (SELECT Id FROM Users LIMIT 1);
                    ";
                }
                userCmd.Parameters.AddWithValue("@FullName", updated.PersonalInfo.FullName ?? "");
                userCmd.Parameters.AddWithValue("@JobTitle", updated.PersonalInfo.JobTitle ?? "");
                userCmd.Parameters.AddWithValue("@PhoneNumber", updated.PersonalInfo.PhoneNumber ?? "");
                userCmd.Parameters.AddWithValue("@PreferredLanguage", updated.PersonalInfo.PreferredLanguage ?? "English (United States)");
                userCmd.Parameters.AddWithValue("@TimeZone", updated.PersonalInfo.TimeZone ?? "(GMT+00:00) London");
                await userCmd.ExecuteNonQueryAsync();
            }
        }

        _logger.LogInformation("Personal account profile updated in SQLite database for UserId={UserId} (IsAdmin={IsAdmin})", userId ?? "default", isAdmin);
        return await GetProfileAsync(userId, userRole);
    }
}
