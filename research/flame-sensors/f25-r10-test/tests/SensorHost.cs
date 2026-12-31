using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;

namespace FlameR10SensorHost {
    public static class Native {
        public static Process Start(string exe, string args) {
            Process p = new Process();
            try {
                p.StartInfo = new ProcessStartInfo(exe, args);
                p.StartInfo.UseShellExecute=false;
                p.StartInfo.CreateNoWindow=true;
                p.StartInfo.RedirectStandardInput=true;
                p.StartInfo.RedirectStandardOutput=true;
                p.StartInfo.RedirectStandardError=true;
                p.StartInfo.EnvironmentVariables.Remove("ANDROID_SERIAL");
                if(!p.Start()) throw new IOException("local child did not start");
                p.StandardInput.Close(); return p;
            } catch {
                try { if(!p.HasExited) p.Kill(); } catch {}
                p.Dispose(); throw;
            }
        }
        public static Task<bool> Pump(Func<bool> f) {
            return Task.Factory.StartNew(f,CancellationToken.None,TaskCreationOptions.LongRunning,TaskScheduler.Default);
        }
        public static bool Drain(Task<bool> o,Task<bool> e,int ms) {
            try {return Task.WaitAll(new Task[]{o,e},ms)&&o.Result&&e.Result;}
            catch {return false;}
        }
        public static bool KillOnlyHost(Process p) {
            try {if(!p.HasExited)p.Kill();return p.WaitForExit(3000);}catch{return false;}
        }
    }
    public sealed class ReadResult {
        public int Code,ActualExitCode=-1;public bool Drain,Truncated,Timeout;
        public long OutBytes,ErrBytes;public string Output;
    }
    public sealed class Prefix {
        readonly byte[] b;int n;long total;
        readonly object gate=new object();
        public Prefix(int cap){if(cap<512||cap>1048576)throw new ArgumentException("bounded cap");b=new byte[cap];}
        public bool Read(Stream stream) {
            try {
                byte[] x=new byte[4096];int count;
                while((count=stream.Read(x,0,x.Length))>0)lock(gate){
                    total+=count;int toCopy=Math.Min(count,b.Length-n);
                    if(toCopy>0){Buffer.BlockCopy(x,0,b,n,toCopy);n+=toCopy;}
                }
                return true;
            }catch{return false;}
        }
        public long Total{get{lock(gate)return total;}}
        public bool Truncated{get{lock(gate)return total>b.Length;}}
        public string Text{get{lock(gate)return Encoding.UTF8.GetString(b,0,n);}}
    }
    public static class ReadOnly {
        public static ReadResult Run(string exe,string args,int cap,int millis) {
            if(millis<=0||millis>20000)throw new ArgumentException("bounded timeout");
            Process p=Native.Start(exe,args);
            Stream os=p.StandardOutput.BaseStream,es=p.StandardError.BaseStream;
            Prefix o=new Prefix(cap),e=new Prefix(4096);
            Task<bool> ot=Native.Pump(()=>o.Read(os)),et=Native.Pump(()=>e.Read(es));
            ReadResult r=new ReadResult();bool exited=false,exitValid=false;
            try {
                try{exited=p.WaitForExit(millis);}catch{}
                if(!exited){r.Timeout=true;exited=Native.KillOnlyHost(p);}
                if(exited)try{r.ActualExitCode=p.ExitCode;exitValid=true;}catch{}
                r.Drain=Native.Drain(ot,et,4000);
                r.Truncated=o.Truncated;r.OutBytes=o.Total;r.ErrBytes=e.Total;r.Output=o.Text;
                r.Code=r.Timeout?124:(!exited||!exitValid||!r.Drain||r.Truncated?125:r.ActualExitCode);
                return r;
            } finally {
                try{if(!p.HasExited)Native.KillOnlyHost(p);}catch{}
                try{os.Dispose();}catch{}try{es.Dispose();}catch{}p.Dispose();
            }
        }
    }
    public sealed class LiveStatus{
        public string Kind,Error;public long Lines,ErrBytes;
        public bool Alive,Closed,WasAliveAtStop;
        public Dictionary<string,long> Counts;
        public string[] First,Last;
    }
    public sealed class Live {
        readonly Process process;readonly Stream os,es;
        readonly Task<bool> ot,et;readonly object gate=new object();
        readonly string kind,slpi;long seen,errBytes;string error;
        readonly Dictionary<string,long> counts=new Dictionary<string,long>();
        readonly List<string> first=new List<string>();readonly Queue<string> last=new Queue<string>();
        bool stopped,closed,wasAlive;
        static readonly Regex ash=new Regex(@"Watchdog timed out during .*forcing SLPI SSR|Forcing SLPI crash with reason code|WatchdogWaiter::WatchdogWaiter|\bASH\s*:.*(?:5 seconds until crash|Error sending force crash req)",RegexOptions.IgnoreCase);
        static readonly Regex handle=new Regex(@"Sensor handles changed, cannot re-enable sensors|Sensor list size changed from \d+ to \d+|Sensor .* not equivalent to previous version|Sensor .* \(handle -?\d+\) did not exist before",RegexOptions.IgnoreCase);
        static readonly Regex reconnect=new Regex(@"SensorDevice::reconnect\(|SensorService::handleDeviceReconnection\(|(?:sensor|HalProxy).{0,80}(?:HAL died|HAL death|halDied|serviceDied|HAL disconnected|HAL reconnect(?:ing|ed))",RegexOptions.IgnoreCase);
        static readonly Regex native=new Regex(@"(?:\bCmdline:|\bExecutable:|Fatal signal)\s*.*(?:android\.hardware\.sensors@2\.0-service\.multihal|sensors@2\.0-ser\b)|\bname:\s*SensorService\s*>>>\s*system_server\s*<<<",RegexOptions.IgnoreCase);
        static readonly Regex kscope=new Regex(@"\b(?:slpi|sdsp|flame_ssc|flame-sensor)\b",RegexOptions.IgnoreCase);
        static readonly Regex kssr=new Regex(@"crash(?:ed| detected)|fatal|forc(?:e|ing).{0,60}SSR|SSR.{0,60}(?:restart|recover|crash|fatal|shutdown|down)|subsystem restart(?:ing|ed| request)|recover(?:ing|ed|y started)|remote processor .* stopped|shutdown (?:request|complete)|watchdog.{0,30}(?:bite|timeout|timed out)|PDR.*(?:down|restart)",RegexOptions.IgnoreCase);
        static readonly Regex kfatal=new Regex(@"kernel panic|watchdog.{0,80}(?:bite|fatal)|BUG:\s*unable to handle kernel",RegexOptions.IgnoreCase);
        public static string Classify(string line,string kind,string slpi){
            if(kind=="kernel"){
                bool scoped=kscope.IsMatch(line)||(!String.IsNullOrEmpty(slpi)&&Regex.IsMatch(line,@"\b"+Regex.Escape(slpi)+@"\b"));
                if(scoped&&kssr.IsMatch(line))return "slpi_ssr_or_recovery";
                if(kfatal.IsMatch(line))return "kernel_fatal";
                return null;
            }
            if(ash.IsMatch(line))return "ash_watchdog_ssr";
            if(handle.IsMatch(line))return "handle_equivalence";
            if(reconnect.IsMatch(line))return "sensor_hal_reconnect";
            if(native.IsMatch(line))return "multihal_native_crash";
            return null;
        }
        public Live(string exe,string args,string name,string rp){
            kind=name;slpi=rp;process=Native.Start(exe,args);
            os=process.StandardOutput.BaseStream;es=process.StandardError.BaseStream;
            ot=Native.Pump(()=>ReadOut());et=Native.Pump(()=>ReadErr());
        }
        bool ReadErr(){
            try{byte[] b=new byte[4096];int n;while((n=es.Read(b,0,b.Length))>0)lock(gate)errBytes+=n;return true;}
            catch{lock(gate)error="stderr";return false;}
        }
        void Line(byte[] buf,int n){
            string line=Encoding.UTF8.GetString(buf,0,n).Trim();
            string code=Classify(line,kind,slpi);
            lock(gate){
                seen++;
                if(code==null)return;
                long v=0;counts.TryGetValue(code,out v);counts[code]=v+1;
                string text=code+": "+(line.Length>420?line.Substring(0,420):line);
                if(first.Count<12)first.Add(text);
                else{if(last.Count>=60)last.Dequeue();last.Enqueue(text);}
            }
        }
        bool ReadOut(){
            byte[] chunk=new byte[4096],line=new byte[8192];int used=0,n;bool overflow=false;
            try{
                while((n=os.Read(chunk,0,chunk.Length))>0){
                    for(int i=0;i<n;i++){
                        byte b=chunk[i];
                        if(b==10){if(!overflow)Line(line,used);used=0;overflow=false;}
                        else if(!overflow){if(used==line.Length){overflow=true;lock(gate)error="oversize_line";}else line[used++]=b;}
                    }
                }
                if(used>0&&!overflow)Line(line,used);
                return true;
            }catch{lock(gate)error="stdout";return false;}
        }
        public LiveStatus Snapshot(){
            lock(gate){
                bool alive=false;
                if(!stopped)try{alive=!process.HasExited&&!ot.IsCompleted;}catch{}
                return new LiveStatus{Kind=kind,Error=error,Lines=seen,ErrBytes=errBytes,Alive=alive,Closed=closed,
                    WasAliveAtStop=wasAlive,Counts=new Dictionary<string,long>(counts),First=first.ToArray(),Last=last.ToArray()};
            }
        }
        public LiveStatus Stop(){
            if(stopped)return Snapshot();
            wasAlive=Snapshot().Alive;
            bool exited=Native.KillOnlyHost(process);
            closed=exited&&Native.Drain(ot,et,4000);
            try{os.Dispose();}catch{}try{es.Dispose();}catch{}process.Dispose();
            stopped=true;return Snapshot();
        }
    }
}
