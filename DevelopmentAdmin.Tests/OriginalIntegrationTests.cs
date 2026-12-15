using NaimeshTally.DevelopmentAdmin.Integrations;
using Xunit;
namespace NaimeshTally.DevelopmentAdmin.Tests;
public sealed class OriginalIntegrationTests
{
    private sealed class Processes(bool? main, bool? gateway) : IOriginalProcesses
    {
        public bool? IsRunning(string filename, string directory) => filename == "naimeshtally.exe" ? main : gateway;
    }
    [Fact] public void MissingInstallationIsUnavailableNotRunning()
    {
        var result = new OriginalInstallationInspector(new OriginalIniReader(), new Processes(true,true)).Inspect("");
        Assert.Equal(IntegrationState.Unavailable,result.OriginalApplication.State);
        Assert.Equal(IntegrationState.Unavailable,result.Gateway.State);
        Assert.Equal(IntegrationState.NotVerified,result.GatewayPort.State);
    }
    [Fact] public void FilePresenceConfigurationAndProcessAreSeparateAndReadOnly()
    {
        var folder=Path.Combine(Path.GetTempPath(),"nt-original-test-"+Guid.NewGuid().ToString("N")); Directory.CreateDirectory(folder);
        try
        {
            File.WriteAllBytes(Path.Combine(folder,"naimeshtally.exe"),[0x4d,0x5a]);
            File.WriteAllBytes(Path.Combine(folder,"naimeshtallygatewayserver.exe"),[0x4d,0x5a]);
            var main=Path.Combine(folder,"naimeshtally.ini");var gateway=Path.Combine(folder,"naimeshtallygateway.ini");
            File.WriteAllText(main,"[TALLY]\nUser TDL=Yes\nTDL=plugin.tdl\nEnable ODBC Server=Yes\nData=private-data\n");
            File.WriteAllText(gateway,"LicServerPort=12345\n");
            var mainBefore=File.ReadAllBytes(main);var gatewayBefore=File.ReadAllBytes(gateway);
            var inspector=new OriginalInstallationInspector(new OriginalIniReader(),new Processes(false,null));
            var result=inspector.Inspect(folder);
            Assert.Equal(IntegrationState.Stopped,result.OriginalApplication.State);
            Assert.Equal(IntegrationState.NotVerified,result.Gateway.State);
            Assert.Equal(IntegrationState.Configured,result.Odbc.State);
            Assert.Equal(IntegrationState.NotVerified,result.GatewayPort.State);
            Assert.Equal(IntegrationState.Unavailable,Assert.Single(result.TdlFiles).State);
            Assert.DoesNotContain("private-data",string.Join(" ",result.ConfigurationSummary));
            Assert.Equal(mainBefore,File.ReadAllBytes(main));Assert.Equal(gatewayBefore,File.ReadAllBytes(gateway));
            File.WriteAllText(Path.Combine(folder,"plugin.tdl"),"test-only");
            Assert.Equal(IntegrationState.Detected,Assert.Single(inspector.Inspect(folder).TdlFiles).State);
        }
        finally { Directory.Delete(folder,true); }
    }
    [Fact] public async Task GatewayProbeRequiresExplicitApprovalAndValidConfig()
    {
        var folder=Path.Combine(Path.GetTempPath(),"nt-original-test-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(folder);
        try
        {
            File.WriteAllText(Path.Combine(folder,"naimeshtallygateway.ini"),"LicServerPort=invalid\n");
            var diagnostic=new GatewayPortDiagnostic(new OriginalIniReader());
            Assert.Equal(IntegrationState.NotVerified,(await diagnostic.CheckApprovedLoopbackAsync(folder,false)).State);
            Assert.Equal(IntegrationState.NotConfigured,(await diagnostic.CheckApprovedLoopbackAsync(folder,true)).State);
        }
        finally { Directory.Delete(folder,true); }
    }
    [Fact] public void MissingTdlsCannotBeReportedAsLoaded()
    {
        var folder=Path.Combine(Path.GetTempPath(),"nt-original-test-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(folder);
        try
        {
            File.WriteAllText(Path.Combine(folder,"naimeshtally.ini"),"TDL=C:\\outside\\external.tdl\nTDL=..\\traversal.tdl\n");
            var result=new OriginalInstallationInspector(new OriginalIniReader(),new Processes(false,false)).Inspect(folder);
            Assert.All(result.TdlFiles, t => Assert.Equal(IntegrationState.NotVerified,t.State));
        }
        finally { Directory.Delete(folder,true); }
    }
}
