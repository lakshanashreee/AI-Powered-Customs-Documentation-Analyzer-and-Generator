using CrossBorderReady.Api.Data;
using CrossBorderReady.Api.Models;
using Microsoft.Data.Sqlite;

namespace CrossBorderReady.Api.Services;

public class AuthService : IAuthService
{
    private readonly ILogger<AuthService> _logger;

    public AuthService(ILogger<AuthService> logger)
    {
        _logger = logger;
    }

    public async Task<AuthResponse> LoginAsync(LoginRequest request)
    {
        _logger.LogInformation("Attempting login for email: {Email}", request.Email);
        var emailTrimmed = request.Email.Trim();

        // 1. Check Admin Database (1 Admin credential in crossborder_admin.db)
        using (var adminConn = new SqliteConnection(DatabaseInitializer.AdminConnectionString))
        {
            await adminConn.OpenAsync();
            using var adminCmd = adminConn.CreateCommand();
            adminCmd.CommandText = "SELECT Id, Email, PasswordHash, Salt, FullName, Role, JobTitle FROM AdminAccounts WHERE LOWER(Email) = LOWER(@Email)";
            adminCmd.Parameters.AddWithValue("@Email", emailTrimmed);

            using var reader = await adminCmd.ExecuteReaderAsync();
            if (await reader.ReadAsync())
            {
                var id = reader.GetString(0);
                var email = reader.GetString(1);
                var storedHash = reader.GetString(2);
                var salt = reader.GetString(3);
                var fullName = reader.GetString(4);
                var role = reader.GetString(5);
                var jobTitle = reader.GetString(6);

                if (DatabaseInitializer.VerifyPassword(request.Password, storedHash, salt))
                {
                    var userDto = new AuthUserDto(id, email, fullName, role, jobTitle);
                    var token = $"cb_jwt_{Guid.NewGuid():N}_{DateTimeOffset.Now.ToUnixTimeSeconds()}";
                    _logger.LogInformation("Admin login successful for {Email} ({FullName})", email, fullName);
                    return new AuthResponse(true, "Authentication successful.", token, userDto);
                }
            }
        }

        // 2. Check Users Database (2 operational user credentials in crossborder_users.db)
        using (var userConn = new SqliteConnection(DatabaseInitializer.UsersConnectionString))
        {
            await userConn.OpenAsync();
            using var command = userConn.CreateCommand();
            command.CommandText = "SELECT Id, Email, PasswordHash, Salt, FullName, Role, JobTitle FROM Users WHERE LOWER(Email) = LOWER(@Email)";
            command.Parameters.AddWithValue("@Email", emailTrimmed);

            using var reader = await command.ExecuteReaderAsync();
            if (await reader.ReadAsync())
            {
                var id = reader.GetString(0);
                var email = reader.GetString(1);
                var storedHash = reader.GetString(2);
                var salt = reader.GetString(3);
                var fullName = reader.GetString(4);
                var role = reader.GetString(5);
                var jobTitle = reader.GetString(6);

                if (DatabaseInitializer.VerifyPassword(request.Password, storedHash, salt))
                {
                    var userDto = new AuthUserDto(id, email, fullName, role, jobTitle);
                    var token = $"cb_jwt_{Guid.NewGuid():N}_{DateTimeOffset.Now.ToUnixTimeSeconds()}";
                    _logger.LogInformation("User login successful for {Email} ({FullName})", email, fullName);
                    return new AuthResponse(true, "Authentication successful.", token, userDto);
                }
            }
        }

        _logger.LogWarning("Invalid credentials attempt for email: {Email}", request.Email);
        return new AuthResponse(
            Success: false,
            Message: "Invalid email or password. Only registered credentials can access CrossBorder Ready.",
            Token: null,
            User: null
        );
    }

    public async Task<List<AuthUserDto>> GetRegisteredUsersAsync()
    {
        var users = new List<AuthUserDto>();

        using (var userConn = new SqliteConnection(DatabaseInitializer.UsersConnectionString))
        {
            await userConn.OpenAsync();
            using var command = userConn.CreateCommand();
            command.CommandText = "SELECT Id, Email, FullName, Role, JobTitle FROM Users";
            using var reader = await command.ExecuteReaderAsync();
            while (await reader.ReadAsync())
            {
                users.Add(new AuthUserDto(
                    reader.GetString(0),
                    reader.GetString(1),
                    reader.GetString(2),
                    reader.GetString(3),
                    reader.GetString(4)
                ));
            }
        }

        using (var adminConn = new SqliteConnection(DatabaseInitializer.AdminConnectionString))
        {
            await adminConn.OpenAsync();
            using var command = adminConn.CreateCommand();
            command.CommandText = "SELECT Id, Email, FullName, Role, JobTitle FROM AdminAccounts";
            using var reader = await command.ExecuteReaderAsync();
            while (await reader.ReadAsync())
            {
                users.Add(new AuthUserDto(
                    reader.GetString(0),
                    reader.GetString(1),
                    reader.GetString(2),
                    reader.GetString(3),
                    reader.GetString(4)
                ));
            }
        }

        return users;
    }
}

