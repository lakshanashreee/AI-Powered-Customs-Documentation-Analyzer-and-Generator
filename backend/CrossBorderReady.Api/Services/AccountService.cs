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

    public async Task<AccountProfileDto> GetProfileAsync()
    {
        using var connection = new SqliteConnection(DatabaseInitializer.ConnectionString);
        await connection.OpenAsync();

        // Fetch real-time activity metrics (0 fake numbers)
        var (invoicesChecked, errorsFixed, reportsSubmitted) = await _shipmentService.GetActivityStatsAsync();

        // 1. Fetch Personal Info from Users table
        using var userCmd = connection.CreateCommand();
        userCmd.CommandText = "SELECT FullName, Email, JobTitle FROM Users LIMIT 1";
        string fullName = "";
        string email = "";
        string jobTitle = "";

        using (var reader = await userCmd.ExecuteReaderAsync())
        {
            if (await reader.ReadAsync())
            {
                fullName = reader.IsDBNull(0) ? "" : reader.GetString(0);
                email = reader.IsDBNull(1) ? "" : reader.GetString(1);
                jobTitle = reader.IsDBNull(2) ? "" : reader.GetString(2);
            }
        }

        var personalInfo = new PersonalInfoDto
        {
            FullName = fullName,
            Email = email,
            PhoneNumber = "",
            JobTitle = jobTitle,
            PreferredLanguage = "English",
            TimeZone = "UTC",
            AvatarUrl = null,
            InvoicesChecked = invoicesChecked,
            ErrorsFixed = errorsFixed,
            ReportsSubmitted = reportsSubmitted
        };

        // 2. Fetch Company & Shipper Details from ShipperProfiles table
        using var shipperCmd = connection.CreateCommand();
        shipperCmd.CommandText = "SELECT CompanyName, BrokerAccountNumber, CompanyAddress, Country, EoriNumber, Ein, IecGstNumber, DefaultShipperName, DefaultShipperContact, DefaultCurrency, DefaultIncoterms, DefaultCountryOfOrigin FROM ShipperProfiles LIMIT 1";

        CompanyShipperDetailsDto companyDetails = new();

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

    public async Task<AccountProfileDto> UpdateProfileAsync(AccountProfileDto updated)
    {
        using var connection = new SqliteConnection(DatabaseInitializer.ConnectionString);
        await connection.OpenAsync();

        if (updated.PersonalInfo != null)
        {
            using var userCmd = connection.CreateCommand();
            userCmd.CommandText = @"
                UPDATE Users
                SET FullName = @FullName,
                    Email = @Email,
                    JobTitle = @JobTitle
                WHERE Id = (SELECT Id FROM Users LIMIT 1);
            ";
            userCmd.Parameters.AddWithValue("@FullName", updated.PersonalInfo.FullName ?? "");
            userCmd.Parameters.AddWithValue("@Email", updated.PersonalInfo.Email ?? "");
            userCmd.Parameters.AddWithValue("@JobTitle", updated.PersonalInfo.JobTitle ?? "");
            await userCmd.ExecuteNonQueryAsync();
        }

        if (updated.CompanyDetails != null)
        {
            using var cmd = connection.CreateCommand();
            cmd.CommandText = @"
                UPDATE ShipperProfiles
                SET CompanyName = @CompanyName,
                    BrokerAccountNumber = @BrokerAccountNumber,
                    CompanyAddress = @CompanyAddress,
                    Country = @Country,
                    EoriNumber = @EoriNumber,
                    Ein = @Ein,
                    IecGstNumber = @IecGstNumber,
                    DefaultShipperName = @DefaultShipperName,
                    DefaultShipperContact = @DefaultShipperContact,
                    DefaultCurrency = @DefaultCurrency,
                    DefaultIncoterms = @DefaultIncoterms,
                    DefaultCountryOfOrigin = @DefaultCountryOfOrigin
                WHERE Id = (SELECT Id FROM ShipperProfiles LIMIT 1);
            ";
            cmd.Parameters.AddWithValue("@CompanyName", updated.CompanyDetails.CompanyName ?? "");
            cmd.Parameters.AddWithValue("@BrokerAccountNumber", updated.CompanyDetails.BrokerAccountNumber ?? "");
            cmd.Parameters.AddWithValue("@CompanyAddress", updated.CompanyDetails.CompanyAddress ?? "");
            cmd.Parameters.AddWithValue("@Country", updated.CompanyDetails.Country ?? "");
            cmd.Parameters.AddWithValue("@EoriNumber", updated.CompanyDetails.EoriNumber ?? "");
            cmd.Parameters.AddWithValue("@Ein", updated.CompanyDetails.Ein ?? "");
            cmd.Parameters.AddWithValue("@IecGstNumber", updated.CompanyDetails.IecGstNumber ?? "");
            cmd.Parameters.AddWithValue("@DefaultShipperName", updated.CompanyDetails.DefaultShipperName ?? "");
            cmd.Parameters.AddWithValue("@DefaultShipperContact", updated.CompanyDetails.DefaultShipperContact ?? "");
            cmd.Parameters.AddWithValue("@DefaultCurrency", updated.CompanyDetails.DefaultCurrency ?? "USD");
            cmd.Parameters.AddWithValue("@DefaultIncoterms", updated.CompanyDetails.DefaultIncoterms ?? "FOB");
            cmd.Parameters.AddWithValue("@DefaultCountryOfOrigin", updated.CompanyDetails.DefaultCountryOfOrigin ?? "");

            await cmd.ExecuteNonQueryAsync();
        }

        if (updated.ValidationPreferences != null)
        {
            _preferences = updated.ValidationPreferences;
        }

        _logger.LogInformation("Account profile updated in SQLite database");
        return await GetProfileAsync();
    }
}
