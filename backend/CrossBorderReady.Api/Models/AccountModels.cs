namespace CrossBorderReady.Api.Models;

public class PersonalInfoDto
{
    public string FullName { get; set; } = "";
    public string Email { get; set; } = "";
    public string PhoneNumber { get; set; } = "";
    public string JobTitle { get; set; } = "";
    public string PreferredLanguage { get; set; } = "English";
    public string TimeZone { get; set; } = "UTC";
    public string? AvatarUrl { get; set; } = null;
    public int InvoicesChecked { get; set; } = 0;
    public int ErrorsFixed { get; set; } = 0;
    public int ReportsSubmitted { get; set; } = 0;
}

public class CompanyShipperDetailsDto
{
    public string CompanyName { get; set; } = "";
    public string BrokerAccountNumber { get; set; } = "";
    public string CompanyAddress { get; set; } = "";
    public string Country { get; set; } = "";
    public string EoriNumber { get; set; } = "";
    public string Ein { get; set; } = "";
    public string IecGstNumber { get; set; } = "";
    public string DefaultShipperName { get; set; } = "";
    public string DefaultShipperContact { get; set; } = "";
    public string DefaultCurrency { get; set; } = "USD";
    public string DefaultIncoterms { get; set; } = "FOB";
    public string DefaultCountryOfOrigin { get; set; } = "";
}

public class ValidationPreferencesDto
{
    public string ValidationStrictness { get; set; } = "Standard"; // "Basic" | "Standard" | "Strict"
    public bool AutoValidateOnUpload { get; set; } = true;
    public bool HighlightMissingFields { get; set; } = true;
    public bool FlagValueCurrencyMismatches { get; set; } = true;
    public bool CheckHsCodeOriginConsistency { get; set; } = true;
    public bool ShowAiExplanations { get; set; } = true;
    public string DefaultReportFormat { get; set; } = "PDF"; // "PDF" | "Excel"
}

public class AccountProfileDto
{
    public PersonalInfoDto PersonalInfo { get; set; } = new();
    public CompanyShipperDetailsDto CompanyDetails { get; set; } = new();
    public ValidationPreferencesDto ValidationPreferences { get; set; } = new();

    public AccountProfileDto() { }

    public AccountProfileDto(PersonalInfoDto personalInfo, CompanyShipperDetailsDto companyDetails, ValidationPreferencesDto validationPreferences)
    {
        PersonalInfo = personalInfo;
        CompanyDetails = companyDetails;
        ValidationPreferences = validationPreferences;
    }
}

public record LoginRequest(
    string Email,
    string Password
);

public record AuthUserDto(
    string Id,
    string Email,
    string FullName,
    string Role,
    string JobTitle
);

public record AuthResponse(
    bool Success,
    string Message,
    string? Token,
    AuthUserDto? User
);



