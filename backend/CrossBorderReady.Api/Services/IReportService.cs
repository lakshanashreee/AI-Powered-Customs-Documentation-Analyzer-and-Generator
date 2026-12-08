using CrossBorderReady.Api.Models;

namespace CrossBorderReady.Api.Services;

public interface IReportService
{
    Task<ReportsResponse> GetReportsAsync(ReportQueryFilter filter);
    Task<ReportItemDto?> GetReportByIdAsync(string id, string? userId = null, string? userRole = null);
    Task<string> ExportReportsCsvAsync(ReportQueryFilter filter);
    Task<string> GetNextReportIdAsync();
    Task AddReportAsync(ReportItemDto report);
    Task<bool> DeleteReportAsync(string id, string? userId = null, string? userRole = null);
    Task<int> DeleteReportsBulkAsync(List<string> ids, string? userId = null, string? userRole = null);
}

