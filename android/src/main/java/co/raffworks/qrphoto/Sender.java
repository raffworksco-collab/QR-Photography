package co.raffworks.qrphoto;

import android.app.*;
import android.content.*;
import android.hardware.usb.*;
import android.mtp.*;
import android.net.Uri;
import android.os.*;
import android.view.*;
import android.widget.*;
import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.util.*;
import java.util.concurrent.*;

public class Sender extends Activity {
    private SharedPreferences prefs;
    private TextView status, cameraStatus;
    private Button usbButton, filesButton;
    private final ScheduledExecutorService network = Executors.newSingleThreadScheduledExecutor();
    private final ExecutorService input = Executors.newSingleThreadExecutor();
    private volatile boolean running;
    private boolean active;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private CameraReader camera;
    private static final long LIMIT = 40L * 1024 * 1024;
    private volatile String message = "";

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("sender",MODE_PRIVATE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int gap = (int)(18*getResources().getDisplayMetrics().density);
        box.setPadding(gap,gap,gap,gap);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(box);
        setContentView(scroll);
        status = new TextView(this);
        cameraStatus = new TextView(this);
        box.addView(status);
        usbButton = button(box,"Mula transfer USB",v -> startUSB());
        filesButton = button(box,"Uji dengan JPG telefon",v -> {
            Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("image/jpeg");
            pick.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
            startActivityForResult(pick,1);
        });
        button(box,"Cuba hantar semula",v -> {
            String id = event();
            if (id.isEmpty()) return;
            for (File file : list(id,".failed")) {
                file.renameTo(new File(dir(id),file.getName().replace(".failed",".jpg")));
            }
            network.execute(this::sendNext);
        });
        box.addView(cameraStatus);
        cameraStatus.setText("Biarkan app terbuka sepanjang transfer.");
        pair(getIntent());
        network.scheduleWithFixedDelay(this::sendNext,0,2,TimeUnit.SECONDS);
    }

    private Button button(LinearLayout box,String label,android.view.View.OnClickListener click) {
        Button b = new Button(this); b.setText(label); b.setOnClickListener(click); box.addView(b); return b;
    }
    @Override public void onNewIntent(Intent intent) {super.onNewIntent(intent);setIntent(intent);pair(intent);}
    private String event() {return prefs.getString("event","");}
    private File dir(String id) {return new File(getFilesDir(),id);}
    private File[] list(String id,String suffix) {
        File[] files = dir(id).listFiles((d,n)->n.endsWith(suffix));
        return files == null ? new File[0] : files;
    }
    private void pair(Intent intent) {
        Uri uri = intent.getData();
        if (uri==null || !"qrphoto".equals(uri.getScheme()) || !"pair".equals(uri.getHost())) return;
        try {
            String id=uri.getLastPathSegment(), key=uri.getQueryParameter("key"), host=uri.getQueryParameter("host");
            URL url=new URL(host);
            if (id==null || !id.matches("[0-9a-f]{32}") || key==null || !key.matches("[0-9a-f]{64}")
                    || !url.getProtocol().equals("http") || !url.getHost().matches("[0-9.]+")
                    || !InetAddress.getByName(url.getHost()).isSiteLocalAddress() || url.getPort()<1
                    || !host.equals("http://"+url.getHost()+":"+url.getPort())) throw new IOException();
            if (prefs.contains(id+"key") && !key.equals(prefs.getString(id+"key",""))) throw new IOException();
            new AlertDialog.Builder(this).setTitle("Pair dengan laptop?")
                .setMessage(host+"\nEvent "+id.substring(0,8))
                .setNegativeButton("Batal",null).setPositiveButton("Pair",(d,w)->{
                    stopUSB();
                    prefs.edit().putString("event",id).putString(id+"key",key).putString(id+"host",host).commit();
                    message="Disambungkan ke event pilihan.";
                    refresh();
                }).show();
        } catch(Exception e) {message="QR tidak sah. Scan QR pairing daripada laptop.";}
    }
    private void refresh() {
        String id=event();
        filesButton.setEnabled(!id.isEmpty());
        usbButton.setEnabled(!id.isEmpty());
        usbButton.setText(running?"Henti transfer USB":"Mula transfer USB");
        status.setText(id.isEmpty()?"Scan QR pairing dengan kamera telefon pada Wi-Fi event.":
            "Event "+id.substring(0,8)+" · "+prefs.getString(id+"host","")+"\nMenunggu "+list(id,".jpg").length+
            " · Diterima laptop "+prefs.getInt(id+"count",0)+" · Gagal "+list(id,".failed").length+
            "\nKod terakhir "+prefs.getString(id+"code","–")+"\n"+message);
    }
    private final Runnable ticker=new Runnable(){public void run(){if(active){refresh();handler.postDelayed(this,1500);}}};
    @Override public void onResume(){super.onResume();active=true;ticker.run();}
    @Override public void onPause(){active=false;handler.removeCallbacks(ticker);super.onPause();}
    @Override public void onDestroy(){stopUSB();network.shutdownNow();input.shutdown();super.onDestroy();}
    @Override protected void onActivityResult(int req,int result,Intent data) {
        super.onActivityResult(req,result,data);
        if(req!=1 || result!=RESULT_OK || data==null) return;
        ArrayList<Uri> uris=new ArrayList<>();
        if(data.getClipData()!=null) for(int i=0;i<data.getClipData().getItemCount();i++) uris.add(data.getClipData().getItemAt(i).getUri());
        else if(data.getData()!=null) uris.add(data.getData());
        String id=event();
        input.execute(()->{
            for(Uri uri:uris) try(InputStream in=getContentResolver().openInputStream(uri)){
                spool(id,(file)->{try(OutputStream out=new FileOutputStream(file)){copy(in,out,LIMIT);}});
            } catch(Exception e){message="Tak dapat masukkan JPG: "+e.getMessage();}
        });
    }
    interface Writer {void write(File target) throws IOException;}
    void spool(String id,Writer writer) throws IOException {
        File folder=dir(id);
        if(!folder.isDirectory() && !folder.mkdirs()) throw new IOException("Storan tidak tersedia.");
        File tmp=File.createTempFile("capture",".part",folder);
        try {
            writer.write(tmp);
            if(tmp.length()==0 || tmp.length()>LIMIT) throw new IOException("JPG kosong atau melebihi 40 MiB.");
            File dest=new File(folder,String.format(Locale.US,"%013d-%s.jpg",System.currentTimeMillis(),UUID.randomUUID()));
            if(!tmp.renameTo(dest)) throw new IOException("Gagal menyimpan queue.");
        } finally {tmp.delete();}
    }
    private static void copy(InputStream in,OutputStream out,long limit) throws IOException {
        byte[] buf=new byte[65536]; long size=0; int n;
        while((n=in.read(buf))!=-1){size+=n;if(size>limit)throw new IOException("Had fail dilepasi.");out.write(buf,0,n);}
    }
    private void sendNext() {
        String id=event();
        if(id.isEmpty())return;
        File[] files=list(id,".jpg");
        Arrays.sort(files);
        for(File file:files){
            if(!event().equals(id) || Thread.currentThread().isInterrupted())return;
            HttpURLConnection c=null;
            try {
                c=(HttpURLConnection)new URL(prefs.getString(id+"host","")+"/api/photographer/upload").openConnection();
                c.setInstanceFollowRedirects(false);
                c.setConnectTimeout(5000);c.setReadTimeout(60000);
                c.setRequestMethod("POST");c.setDoOutput(true);c.setFixedLengthStreamingMode(file.length());
                c.setRequestProperty("Content-Type","image/jpeg");
                c.setRequestProperty("Authorization","Bearer "+prefs.getString(id+"key",""));
                c.setRequestProperty("X-QR-Event",id);
                try(InputStream in=new FileInputStream(file);OutputStream out=c.getOutputStream()){copy(in,out,LIMIT);}
                int code=c.getResponseCode();
                if(code==400 || code==413 || code==415){
                    if(!file.renameTo(new File(dir(id),file.getName().replace(".jpg",".failed"))))return;
                    message="JPG ditolak oleh laptop ("+code+").";continue;
                }
                if(code!=200 && code!=201){message=code==403?"Scan semula QR event yang betul.":"Laptop belum tersedia ("+code+").";return;}
                ByteArrayOutputStream reply=new ByteArrayOutputStream();
                try(InputStream in=c.getInputStream()){copy(in,reply,4096);}
                JSONObject ack=new JSONObject(reply.toString("UTF-8"));
                if(!id.equals(ack.getString("event")))throw new IOException("Event berlainan");
                String photoCode=ack.getString("code");
                if(!photoCode.matches("[A-Z][A-Z0-9]{0,11}-[0-9]{5,}"))throw new IOException("Kod galeri tidak sah");
                if(!file.delete())throw new IOException("Gagal mengemas kini queue");
                prefs.edit().putInt(id+"count",prefs.getInt(id+"count",0)+1).putString(id+"code",photoCode).commit();
                message="JPG diterima.";
            } catch(Exception e){message="Menunggu laptop. Queue disimpan pada telefon.";return;}
            finally{if(c!=null)c.disconnect();}
        }
    }
    private void stopUSB(){
        running=false;
        if(camera!=null){camera.stop();camera=null;}
    }
    private void startUSB(){
        if(running){stopUSB();cameraStatus.setText("Transfer USB dihentikan.");refresh();return;}
        String id=event();
        running=true;
        camera=new CameraReader(this,id);
        camera.start();
        refresh();
    }
    void cameraNote(CameraReader from,String text,boolean ended){
        runOnUiThread(()->{if(camera!=from)return;cameraStatus.setText(text);if(ended){running=false;camera=null;}refresh();});
    }
}
