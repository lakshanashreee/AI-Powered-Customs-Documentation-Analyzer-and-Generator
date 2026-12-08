using System.Text;
using System.Text.Json;
using CrossBorderReady.Api.Data;
using CrossBorderReady.Api.Models;
using Microsoft.Data.Sqlite;

namespace CrossBorderReady.Api.Services;

public class ReportService : IReportService
{
    private readonly List<ReportItemDto> _userReports = new();
    private readonly List<ReportItemDto> _adminReports = new();
    private readonly ILogger<ReportService> _logger;

    public ReportService(ILogger<ReportService> logger)
    {
        _logger = logger;
        LoadReportsFromDatabases();
    }

    private void LoadReportsFromDatabases()
    {
        // 1. Load active user-visible reports from crossborder_users.db
        try
        {
            using var userConn = new SqliteConnection(DatabaseInitializer.UsersConnectionString);
            userConn.Open();

            using var cmd = userConn.CreateCommand();
            cmd.CommandText = @"
                SELECT ReportId, ShipmentId, InvoiceName, GeneratedDateTime, Route, Status, IssuesCount, 
                       ReadinessScore, Seller, Buyer, LineItems, DetectedIssuesJson, SuggestedCorrectionsJson,
                       AuditRecordsJson, SubmittedAt, CriticalIssues, Warnings, PassedChecks,
                       CreatedByUserId, CreatedByUserName, CreatedByRole
                FROM ValidationReports
                ORDER BY GeneratedDateTime DESC, rowid DESC;
            ";

            using var reader = cmd.ExecuteReader();
            while (reader.Read())
            {
                _userReports.Add(ReadReportRow(reader, hasAdminLifecycleCols: false));
            }
            _logger.LogInformation("Loaded {Count} user reports from crossborder_users.db.", _userReports.Count);
        }
        catch (Exception ex)
        {
            _logger.LogError(ex, "Failed to load user reports from crossborder_users.db.");
        }

        // 2. Load master oversight reports (Active + Deleted by User) from crossborder_admin.db
        try
        {
            using var adminConn = new SqliteConnection(DatabaseInitializer.AdminConnectionString);
            adminConn.Open();

            using var cmd = adminConn.CreateCommand();
            cmd.CommandText = @"
                SELECT ReportId, ShipmentId, InvoiceName, GeneratedDateTime, Route, Status, IssuesCount, 
                       ReadinessScore, Seller, Buyer, LineItems, DetectedIssuesJson, SuggestedCorrectionsJson,
                       AuditRecordsJson, SubmittedAt, CriticalIssues, Warnings, PassedChecks,
                       CreatedByUserId, CreatedByUserName, CreatedByRole,
                       IsDeletedByUser, UserLifecycleStatus, DeletedByUserAt
                FROM AdminReports
                ORDER BY GeneratedDateTime DESC, rowid DESC;
            ";

            using var reader = cmd.ExecuteReader();
            while (reader.Read())
            {
                _adminReports.Add(ReadReportRow(reader, hasAdminLifecycleCols: true));
            }
            _logger.LogInformation("Loaded {Count} admin oversight reports from crossborder_admin.db.", _adminReports.Count);
        }
        catch (Exception ex)
        {
            _logger.LogError(ex, "Failed to load admin oversight reports from crossborder_admin.db.");
        }
    }

    private static ReportItemDto ReadReportRow(SqliteDataReader reader, bool hasAdminLifecycleCols)
    {
        var issuesJson = reader.IsDBNull(11) ? "[]" : reader.GetString(11);
        var corrJson = reader.IsDBNull(12) ? "[]" : reader.GetString(12);
        var auditJson = reader.IsDBNull(13) ? "[]" : reader.GetString(13);
        var subRef = reader.IsDBNull(14) ? null : reader.GetString(14);
        var critIssues = reader.IsDBNull(15) ? 0 : reader.GetInt32(15);
        var warnIssues = reader.IsDBNull(16) ? reader.GetInt32(6) : reader.GetInt32(16);
        var passedChecks = reader.IsDBNull(17) ? 0 : reader.GetInt32(17);
        var createdByUserId = reader.IsDBNull(18) ? "" : reader.GetString(18);
        var createdByUserName = reader.IsDBNull(19) ? "" : reader.GetString(19);
        var createdByRole = reader.IsDBNull(20) ? "" : reader.GetString(20);

        bool isDeletedByUser = false;
        string lifecycleStatus = "Active";
        string? deletedAt = null;
        if (hasAdminLifecycleCols)
        {
            isDeletedByUser = !reader.IsDBNull(21) && reader.GetInt32(21) != 0;
            lifecycleStatus = reader.IsDBNull(22) || string.IsNullOrWhiteSpace(reader.GetString(22))
                ? (isDeletedByUser ? "Deleted by User" : "Active")
                : reader.GetString(22);
            deletedAt = reader.IsDBNull(23) ? null : reader.GetString(23);
        }

        var detectedIssues = JsonSerializer.Deserialize<List<string>>(issuesJson) ?? new List<string>();
        var suggestedCorrections = JsonSerializer.Deserialize<List<string>>(corrJson) ?? new List<string>();
        List<AuditRecordDto>? auditRecords = null;
        try
        {
            auditRecords = JsonSerializer.Deserialize<List<AuditRecordDto>>(auditJson);
        }
        catch { }

        return new ReportItemDto(
            Id: reader.GetString(0),
            ReportId: reader.GetString(0),
            ShipmentId: reader.GetString(1),
            InvoiceName: reader.GetString(2),
            GeneratedDateTime: reader.GetString(3),
            Route: reader.GetString(4),
            Status: reader.GetString(5),
            IssuesCount: reader.GetInt32(6),
            Seller: reader.GetString(8),
            Buyer: reader.GetString(9),
            LineItems: reader.GetString(10),
            ReadinessScore: reader.GetInt32(7),
            CriticalIssues: critIssues,
            Warnings: warnIssues,
            PassedChecks: passedChecks,
            DetectedIssues: detectedIssues,
            SuggestedCorrections: suggestedCorrections,
            AuditRecords: auditRecords,
            SubmissionReference: subRef,
            CreatedByUserId: createdByUserId,
            CreatedByUserName: createdByUserName,
            CreatedByRole: createdByRole,
            IsDeletedByUser: isDeletedByUser,
            UserLifecycleStatus: lifecycleStatus,
            DeletedByUserAt: deletedAt
        );
    }

    public Task<string> GetNextReportIdAsync()
    {
        int maxNum = 0;
        foreach (var r in _adminReports.Concat(_userReports))
        {
            var m = System.Text.RegularExpressions.Regex.Match(r.ReportId ?? "", @"^RPT-(\d+)$");
            if (m.Success && int.TryParse(m.Groups[1].Value, out int n) && n > maxNum)
                maxNum = n;
        }
        try
        {
            using var adminConn = new SqliteConnection(DatabaseInitializer.AdminConnectionString);
            adminConn.Open();
            using var cmd = adminConn.CreateCommand();
            cmd.CommandText = "SELECT ReportId FROM AdminReports;";
            using var reader = cmd.ExecuteReader();
            while (reader.Read())
            {
                var m = System.Text.RegularExpressions.Regex.Match(reader.GetString(0), @"^RPT-(\d+)$");
                if (m.Success && int.TryParse(m.Groups[1].Value, out int n) && n > maxNum)
                    maxNum = n;
            }
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "Could not scan crossborder_admin.db AdminReports for max ReportId.");
        }
        return Task.FromResult($"RPT-{maxNum + 1}");
    }

    public Task AddReportAsync(ReportItemDto report)
    {
        var activeReport = report with { IsDeletedByUser = false, UserLifecycleStatus = "Active", DeletedByUserAt = null };

        _userReports.RemoveAll(r => r.ReportId.Equals(activeReport.ReportId, StringComparison.OrdinalIgnoreCase));
        _userReports.Insert(0, activeReport);

        _adminReports.RemoveAll(r => r.ReportId.Equals(activeReport.ReportId, StringComparison.OrdinalIgnoreCase));
        _adminReports.Insert(0, activeReport);

        // 1. Persist to crossborder_users.db
        try
        {
            using var userConn = new SqliteConnection(DatabaseInitializer.UsersConnectionString);
            userConn.Open();
            using var cmd = userConn.CreateCommand();
            cmd.CommandText = @"
                INSERT OR REPLACE INTO ValidationReports (
                    ReportId, ShipmentId, InvoiceName, GeneratedDateTime, Route, Status, 
                    IssuesCount, ReadinessScore, CriticalIssues, Warnings, PassedChecks, Seller, Buyer, LineItems, 
                    DetectedIssuesJson, SuggestedCorrectionsJson, AuditRecordsJson, SubmittedAt,
                    CreatedByUserId, CreatedByUserName, CreatedByRole
                ) VALUES (
                    @ReportId, @ShipmentId, @InvoiceName, @GeneratedDateTime, @Route, @Status,
                    @IssuesCount, @ReadinessScore, @CriticalIssues, @Warnings, @PassedChecks, @Seller, @Buyer, @LineItems,
                    @DetectedIssuesJson, @SuggestedCorrectionsJson, @AuditRecordsJson, @SubmittedAt,
                    @CreatedByUserId, @CreatedByUserName, @CreatedByRole
                );
            ";
            BindCommonReportParams(cmd, activeReport);
            cmd.ExecuteNonQuery();
        }
        catch (Exception ex)
        {
            _logger.LogError(ex, "Failed persisting report {ReportId} to crossborder_users.db.", activeReport.ReportId);
        }

        // 2. Mirror to crossborder_admin.db
        try
        {
            using var adminConn = new SqliteConnection(DatabaseInitializer.AdminConnectionString);
            adminConn.Open();
            using var cmd = adminConn.CreateCommand();
            cmd.CommandText = @"
                INSERT OR REPLACE INTO AdminReports (
                    ReportId, ShipmentId, InvoiceName, GeneratedDateTime, Route, Status, 
                    IssuesCount, ReadinessScore, CriticalIssues, Warnings, PassedChecks, Seller, Buyer, LineItems, 
                    DetectedIssuesJson, SuggestedCorrectionsJson, AuditRecordsJson, SubmittedAt,
                    CreatedByUserId, CreatedByUserName, CreatedByRole,
                    IsDeletedByUser, UserLifecycleStatus, DeletedByUserAt
                ) VALUES (
                    @ReportId, @ShipmentId, @InvoiceName, @GeneratedDateTime, @Route, @Status,
                    @IssuesCount, @ReadinessScore, @CriticalIssues, @Warnings, @PassedChecks, @Seller, @Buyer, @LineItems,
                    @DetectedIssuesJson, @SuggestedCorrectionsJson, @AuditRecordsJson, @SubmittedAt,
                    @CreatedByUserId, @CreatedByUserName, @CreatedByRole,
                    0, 'Active', NULL
                );
            ";
            BindCommonReportParams(cmd, activeReport);
            cmd.ExecuteNonQuery();
            _logger.LogInformation("Persisted report {ReportId} to both crossborder_users.db and crossborder_admin.db.", activeReport.ReportId);
        }
        catch (Exception ex)
        {
            _logger.LogError(ex, "Failed persisting report {ReportId} to crossborder_admin.db.", activeReport.ReportId);
        }

        return Task.CompletedTask;
    }

    private static void BindCommonReportParams(SqliteCommand cmd, ReportItemDto report)
    {
        cmd.Parameters.AddWithValue("@ReportId", report.ReportId);
        cmd.Parameters.AddWithValue("@ShipmentId", report.ShipmentId);
        cmd.Parameters.AddWithValue("@InvoiceName", report.InvoiceName);
        cmd.Parameters.AddWithValue("@GeneratedDateTime", report.GeneratedDateTime);
        cmd.Parameters.AddWithValue("@Route", report.Route);
        cmd.Parameters.AddWithValue("@Status", report.Status);
        cmd.Parameters.AddWithValue("@IssuesCount", report.IssuesCount);
        cmd.Parameters.AddWithValue("@ReadinessScore", report.ReadinessScore);
        cmd.Parameters.AddWithValue("@CriticalIssues", report.CriticalIssues);
        cmd.Parameters.AddWithValue("@Warnings", report.Warnings);
        cmd.Parameters.AddWithValue("@PassedChecks", report.PassedChecks);
        cmd.Parameters.AddWithValue("@Seller", report.Seller);
        cmd.Parameters.AddWithValue("@Buyer", report.Buyer);
        cmd.Parameters.AddWithValue("@LineItems", report.LineItems);
        cmd.Parameters.AddWithValue("@DetectedIssuesJson", JsonSerializer.Serialize(report.DetectedIssues));
        cmd.Parameters.AddWithValue("@SuggestedCorrectionsJson", JsonSerializer.Serialize(report.SuggestedCorrections));
        cmd.Parameters.AddWithValue("@AuditRecordsJson", JsonSerializer.Serialize(report.AuditRecords ?? new List<AuditRecordDto>()));
        cmd.Parameters.AddWithValue("@SubmittedAt", (object?)report.SubmissionReference ?? DBNull.Value);
        cmd.Parameters.AddWithValue("@CreatedByUserId", report.CreatedByUserId ?? "");
        cmd.Parameters.AddWithValue("@CreatedByUserName", report.CreatedByUserName ?? "");
        cmd.Parameters.AddWithValue("@CreatedByRole", report.CreatedByRole ?? "");
    }

    private static bool IsAdminUser(string? userId, string? userRole)
    {
        return string.Equals(userId, "user-2", StringComparison.OrdinalIgnoreCase) ||
               (!string.IsNullOrWhiteSpace(userRole) && userRole.Contains("Admin", StringComparison.OrdinalIgnoreCase));
    }

    private static bool CanUserAccessReport(ReportItemDto r, string? userId)
    {
        if (string.IsNullOrWhiteSpace(userId)) return false;
        return string.Equals(r.CreatedByUserId, userId, StringComparison.OrdinalIgnoreCase);
    }

    public Task<bool> DeleteReportAsync(string id, string? userId = null, string? userRole = null)
    {
        bool isAdmin = IsAdminUser(userId, userRole);

        if (isAdmin)
        {
            // Admin permanent delete: remove from BOTH crossborder_admin.db AND crossborder_users.db
            int removedAdmin = _adminReports.RemoveAll(r => r.Id.Equals(id, StringComparison.OrdinalIgnoreCase) || r.ReportId.Equals(id, StringComparison.OrdinalIgnoreCase));
            int removedUser = _userReports.RemoveAll(r => r.Id.Equals(id, StringComparison.OrdinalIgnoreCase) || r.ReportId.Equals(id, StringComparison.OrdinalIgnoreCase));
            int dbRows = 0;

            try
            {
                using var adminConn = new SqliteConnection(DatabaseInitializer.AdminConnectionString);
                adminConn.Open();
                using var cmd = adminConn.CreateCommand();
                cmd.CommandText = "DELETE FROM AdminReports WHERE ReportId = @Id;";
                cmd.Parameters.AddWithValue("@Id", id);
                dbRows += cmd.ExecuteNonQuery();
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Failed deleting report {ReportId} from crossborder_admin.db.", id);
            }

            try
            {
                using var userConn = new SqliteConnection(DatabaseInitializer.UsersConnectionString);
                userConn.Open();
                using var cmd = userConn.CreateCommand();
                cmd.CommandText = "DELETE FROM ValidationReports WHERE ReportId = @Id;";
                cmd.Parameters.AddWithValue("@Id", id);
                dbRows += cmd.ExecuteNonQuery();
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Failed deleting report {ReportId} from crossborder_users.db.", id);
            }

            _logger.LogInformation("Admin permanently deleted report {ReportId} from both databases.", id);
            return Task.FromResult(removedAdmin > 0 || removedUser > 0 || dbRows > 0);
        }
        else
        {
            // Regular user delete: remove from crossborder_users.db, but retain in crossborder_admin.db marked "Deleted by <UserName>"
            var target = _userReports.FirstOrDefault(r => r.Id.Equals(id, StringComparison.OrdinalIgnoreCase) || r.ReportId.Equals(id, StringComparison.OrdinalIgnoreCase));
            if (target == null || !CanUserAccessReport(target, userId))
            {
                return Task.FromResult(false);
            }

            int removedUser = _userReports.RemoveAll(r => r.Id.Equals(id, StringComparison.OrdinalIgnoreCase) || r.ReportId.Equals(id, StringComparison.OrdinalIgnoreCase));
            try
            {
                using var userConn = new SqliteConnection(DatabaseInitializer.UsersConnectionString);
                userConn.Open();
                using var cmd = userConn.CreateCommand();
                cmd.CommandText = "DELETE FROM ValidationReports WHERE ReportId = @Id;";
                cmd.Parameters.AddWithValue("@Id", id);
                cmd.ExecuteNonQuery();
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Failed deleting report {ReportId} from crossborder_users.db.", id);
            }

            var actorName = !string.IsNullOrWhiteSpace(target.CreatedByUserName) ? target.CreatedByUserName : (userId ?? "User");
            var lifecycleLabel = $"Deleted by {actorName}";
            var deletedAt = DateTime.Now.ToString("yyyy-MM-dd HH:mm");

            var adminIdx = _adminReports.FindIndex(r => r.Id.Equals(id, StringComparison.OrdinalIgnoreCase) || r.ReportId.Equals(id, StringComparison.OrdinalIgnoreCase));
            if (adminIdx >= 0)
            {
                _adminReports[adminIdx] = _adminReports[adminIdx] with
                {
                    IsDeletedByUser = true,
                    UserLifecycleStatus = lifecycleLabel,
                    DeletedByUserAt = deletedAt
                };
            }

            try
            {
                using var adminConn = new SqliteConnection(DatabaseInitializer.AdminConnectionString);
                adminConn.Open();
                using var cmd = adminConn.CreateCommand();
                cmd.CommandText = @"
                    UPDATE AdminReports
                    SET IsDeletedByUser = 1,
                        UserLifecycleStatus = @LifecycleStatus,
                        DeletedByUserAt = @DeletedAt
                    WHERE ReportId = @Id;
                ";
                cmd.Parameters.AddWithValue("@LifecycleStatus", lifecycleLabel);
                cmd.Parameters.AddWithValue("@DeletedAt", deletedAt);
                cmd.Parameters.AddWithValue("@Id", id);
                cmd.ExecuteNonQuery();
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Failed updating deletion archive status for report {ReportId} in crossborder_admin.db.", id);
            }

            _logger.LogInformation("User {UserId} deleted report {ReportId}; removed from Users DB and archived as '{Status}' in Admin DB.", userId, id, lifecycleLabel);
            return Task.FromResult(removedUser > 0);
        }
    }

    public async Task<int> DeleteReportsBulkAsync(List<string> ids, string? userId = null, string? userRole = null)
    {
        if (ids == null || ids.Count == 0) return 0;

        int deletedCount = 0;
        foreach (var id in ids.Distinct(StringComparer.OrdinalIgnoreCase))
        {
            if (string.IsNullOrWhiteSpace(id)) continue;
            if (await DeleteReportAsync(id, userId, userRole))
            {
                deletedCount++;
            }
        }
        return deletedCount;
    }

    public Task<ReportsResponse> GetReportsAsync(ReportQueryFilter filter)
    {
        bool isAdmin = IsAdminUser(filter.UserId, filter.UserRole);
        var scopedReports = isAdmin
            ? _adminReports.ToList()
            : _userReports.Where(r => CanUserAccessReport(r, filter.UserId)).ToList();

        var query = scopedReports.AsEnumerable();

        if (!string.IsNullOrWhiteSpace(filter.SearchQuery))
        {
            var q = filter.SearchQuery.Trim().ToLowerInvariant();
            query = query.Where(r =>
                r.ReportId.ToLowerInvariant().Contains(q) ||
                r.ShipmentId.ToLowerInvariant().Contains(q) ||
                r.InvoiceName.ToLowerInvariant().Contains(q) ||
                r.Seller.ToLowerInvariant().Contains(q) ||
                r.Buyer.ToLowerInvariant().Contains(q) ||
                (r.CreatedByUserName ?? "").ToLowerInvariant().Contains(q)
            );
        }

        if (!string.IsNullOrWhiteSpace(filter.Status) && !filter.Status.Equals("All", StringComparison.OrdinalIgnoreCase))
        {
            query = query.Where(r => r.Status.Equals(filter.Status, StringComparison.OrdinalIgnoreCase));
        }

        if (!string.IsNullOrWhiteSpace(filter.Destination) && !filter.Destination.Equals("All", StringComparison.OrdinalIgnoreCase))
        {
            query = query.Where(r => r.Route.Contains(filter.Destination, StringComparison.OrdinalIgnoreCase));
        }

        var list = query.ToList();

        var total = scopedReports.Count;
        var passed = scopedReports.Count(r => r.Status.Equals("Passed", StringComparison.OrdinalIgnoreCase));
        var needsReview = scopedReports.Count(r => r.Status.Equals("Needs Review", StringComparison.OrdinalIgnoreCase));
        var failed = scopedReports.Count(r => r.Status.Equals("Failed", StringComparison.OrdinalIgnoreCase));

        var stats = new ReportSummaryStatsDto(
            TotalReports: total,
            PassedCount: passed,
            NeedsReviewCount: needsReview,
            FailedCount: failed
        );

        return Task.FromResult(new ReportsResponse(list, list.Count, stats));
    }

    public Task<ReportItemDto?> GetReportByIdAsync(string id, string? userId = null, string? userRole = null)
    {
        if (IsAdminUser(userId, userRole))
        {
            return Task.FromResult(_adminReports.FirstOrDefault(r => r.Id == id || r.ReportId.Equals(id, StringComparison.OrdinalIgnoreCase)));
        }
        var report = _userReports.FirstOrDefault(r => (r.Id == id || r.ReportId.Equals(id, StringComparison.OrdinalIgnoreCase)) && CanUserAccessReport(r, userId));
        return Task.FromResult(report);
    }

    public Task<string> ExportReportsCsvAsync(ReportQueryFilter filter)
    {
        var sb = new StringBuilder();
        sb.AppendLine("REPORT ID,SHIPMENT ID,INVOICE NAME,DATE,ROUTE,STATUS,ISSUES COUNT,SELLER,BUYER,READINESS");

        bool isAdmin = IsAdminUser(filter.UserId, filter.UserRole);
        var query = isAdmin
            ? _adminReports.AsEnumerable()
            : _userReports.Where(r => CanUserAccessReport(r, filter.UserId));

        if (!string.IsNullOrWhiteSpace(filter.SearchQuery))
        {
            var q = filter.SearchQuery.Trim().ToLowerInvariant();
            query = query.Where(r => r.ReportId.ToLowerInvariant().Contains(q) || r.ShipmentId.ToLowerInvariant().Contains(q));
        }

        foreach (var r in query)
        {
            sb.AppendLine($"\"{r.ReportId}\",\"{r.ShipmentId}\",\"{r.InvoiceName}\",\"{r.GeneratedDateTime}\",\"{r.Route}\",\"{r.Status}\",\"{r.IssuesCount}\",\"{r.Seller}\",\"{r.Buyer}\",\"{r.ReadinessScore}\"");
        }

        return Task.FromResult(sb.ToString());
    }
}
