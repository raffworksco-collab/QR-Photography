package co.raffworks.qrphoto;

import android.app.*;
import android.content.*;
import android.hardware.usb.*;
import android.mtp.*;
import android.net.Uri;
import android.database.Cursor;
import android.provider.OpenableColumns;
import android.graphics.Color;
import android.graphics.Typeface;
import com.google.zxing.integration.android.IntentIntegrator;
import com.google.zxing.integration.android.IntentResult;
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
    private TextView status, cameraStatus, history, summary, receiptTitle;
    private Button scan, older, newer;
    private EditText photographer;
    private boolean dark;
    private LinearLayout screen;
    private final List<LinearLayout> panels=new ArrayList<>();
    private Switch themeButton;
    private Button disconnect;
    private final java.util.List<TextView> themedLabels = new ArrayList<>();
    private final java.util.List<Button> themedButtons = new ArrayList<>();
    private TextView waiting, received, failed;
    private Receipts receipts;
    private int offset;
    private String pickerEvent;
    private static final int GREEN = 0xff174c3c;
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
        scroll.setFillViewport(true);
        scroll.addView(box);
        setContentView(scroll);
        receipts = new Receipts(this);
        pickerEvent = state == null ? null : state.getString("pickerEvent");
        screen = box;
        dark = prefs.getBoolean("darkMode",false);
        getWindow().setStatusBarColor(GREEN);
        android.graphics.Rect insets = new android.graphics.Rect();
        box.setOnApplyWindowInsetsListener((v,w)->{
            insets.set(w.getSystemWindowInsetLeft(),w.getSystemWindowInsetTop(),w.getSystemWindowInsetRight(),w.getSystemWindowInsetBottom());
            v.setPadding(gap+insets.left,gap+insets.top,gap+insets.right,gap+insets.bottom);
            return w;
        });
        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        box.addView(top);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.q_shutter);
        int iconSize = (int)(36 * getResources().getDisplayMetrics().density);
        top.addView(logo,new LinearLayout.LayoutParams(iconSize,iconSize));
        TextView brand = label(top,"QR Photographer",16,true);
        brand.setLayoutParams(new LinearLayout.LayoutParams(0,-2,1));
        themeButton=new Switch(this);
        themeButton.setText("Dark mode  ");
        themeButton.setChecked(dark);
        themeButton.setTrackTintList(new android.content.res.ColorStateList(new int[][]{{android.R.attr.state_checked},{}},new int[]{0xff9373ef,0xff889799}));
        top.addView(themeButton);
        themeButton.setOnCheckedChangeListener((button,checked)->{
            dark=checked;prefs.edit().putBoolean("darkMode",dark).apply();applyTheme();
        });
        LinearLayout station=panel(box);
        status = label(station,"",36,true);
        status.setTypeface(Typeface.SERIF);
        photographer = new EditText(this);
        photographer.setSingleLine(true);
        photographer.setHint("Photographer name (optional)");
        photographer.setContentDescription("Photographer name");
        photographer.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(48)});
        photographer.setText(prefs.getString("photographer",""));
        photographer.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) {
                prefs.edit().putString("photographer",s.toString().trim()).apply();
            }
            public void afterTextChanged(android.text.Editable s) {}
        });
        station.addView(photographer);
        LinearLayout metrics = new LinearLayout(this);
        station.addView(metrics);
        waiting = metric(metrics);
        received = metric(metrics);
        failed = metric(metrics);
        scan = button(station,"Connect to event",v -> new IntentIntegrator(this)
            .setDesiredBarcodeFormats(IntentIntegrator.QR_CODE).setPrompt("Scan the crew pass on the operator desk")
            .setCaptureActivity(PortraitScanner.class).setBeepEnabled(false).setOrientationLocked(false).initiateScan());
        disconnect=button(station,"Disconnect event",v->{
            String id=event();
            if(id.isEmpty())return;
            new AlertDialog.Builder(this).setTitle("Disconnect event?")
                .setMessage("Queued photos for this event will resume when you reconnect.")
                .setNegativeButton("Cancel",null).setPositiveButton("Disconnect",(dialog,which)->{
                    stopUSB();
                    prefs.edit().remove("event").remove(id+"host").remove(id+"key").apply();
                    offset=0;message="Disconnected.";applyTheme();refresh();
                }).show();
        });
        LinearLayout capture=panel(box);
        label(capture,"Photo transfer",22,true).setTypeface(Typeface.SERIF);
        LinearLayout transfer = new LinearLayout(this); capture.addView(transfer);
        usbButton = button(transfer,"Start USB transfer",v -> startUSB());
        filesButton = button(transfer,"Select JPGs",v -> {
            pickerEvent = captureEvent();
            Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("image/jpeg");
            pick.addCategory(Intent.CATEGORY_OPENABLE);
            pick.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
            startActivityForResult(pick,1);
        });
        for (Button action : new Button[]{usbButton,filesButton}) {
            LinearLayout.LayoutParams layout=new LinearLayout.LayoutParams(0,-2,1);
            layout.setMargins(3,4,3,4);
            action.setLayoutParams(layout);
        }
        cameraStatus = label(capture,"",14,false);
        summary = label(capture,"",14,false);
        LinearLayout archive=panel(box);
        receiptTitle = label(archive,"Transfer history",22,true);
        receiptTitle.setTypeface(Typeface.SERIF);
        history = label(archive,"",16,false);
        history.setTextIsSelectable(true);
        newer = button(archive,"Newer receipts",v->{offset=Math.max(0,offset-20);refresh();});
        older = button(archive,"Older receipts",v->{offset+=20;refresh();});
        try{
            String version=getPackageManager().getPackageInfo(getPackageName(),0).versionName;
            label(box,"QR Photographer · Version "+version,13,false);
        }catch(android.content.pm.PackageManager.NameNotFoundException ignored){}
        applyTheme();
        box.setFocusableInTouchMode(true);
        box.requestFocus();
        if(state==null) pair(getIntent());
        network.scheduleWithFixedDelay(this::sendNext,0,2,TimeUnit.SECONDS);
    }

    private android.graphics.drawable.GradientDrawable surface(int color) {
        android.graphics.drawable.GradientDrawable shape = new android.graphics.drawable.GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(12 * getResources().getDisplayMetrics().density);
        return shape;
    }

    private LinearLayout panel(LinearLayout parent) {
        int inset=(int)(16*getResources().getDisplayMetrics().density);
        LinearLayout panel=new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(inset,inset,inset,inset);
        LinearLayout.LayoutParams layout=new LinearLayout.LayoutParams(-1,-2);
        layout.topMargin=inset;
        parent.addView(panel,layout);
        panels.add(panel);
        return panel;
    }

    private void applyTheme() {
        android.view.WindowInsetsController bars = android.os.Build.VERSION.SDK_INT >= 30 ? getWindow().getInsetsController() : null;
        if (bars != null) bars.setSystemBarsAppearance(dark ? 0 : android.view.WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS,android.view.WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS);
        int ink = dark ? 0xffedf7f0 : 0xff182e25;
        int panel = dark ? 0xff23342b : 0xffdfeae2;
        screen.setBackgroundColor(dark ? 0xff111916 : 0xfff6f3ed);
        for(LinearLayout group:panels)group.setBackground(surface(dark?0xff1b302f:0xfffffdf7));
        for (TextView label : themedLabels) label.setTextColor(ink);
        for (TextView metric : new TextView[]{waiting,received,failed}) {
            metric.setTextColor(ink);
            metric.setBackground(surface(panel));
        }
        failed.setTextColor(dark ? 0xffffb4aa : 0xff8a342d);
        photographer.setTextColor(ink);
        photographer.setHintTextColor(dark ? 0xffa8bdb0 : 0xff4a6457);
        history.setBackground(surface(panel));
        for (Button button : themedButtons) {
            boolean primary = button == scan;
            button.setBackgroundTintList(null);
            button.setBackground(surface(primary ? (dark ? 0xffadf4ce : GREEN) : panel));
            button.setTextColor(primary && !dark ? Color.WHITE : primary ? 0xff153126 : ink);
        }
        themeButton.setTextColor(ink);
    }

    private TextView metric(LinearLayout container) {
        TextView view = new TextView(this);
        view.setTextColor(GREEN);
        view.setTextSize(15);
        view.setGravity(Gravity.CENTER);
        view.setPadding(3,18,3,18);
        view.setBackgroundColor(0xffe4f0e9);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0,-2,1);
        params.setMargins(0,4,4,4);
        container.addView(view,params);
        return view;
    }
    private TextView label(LinearLayout box,String title,int size,boolean bold) {
        TextView view = new TextView(this);
        view.setText(title);view.setTextSize(size);view.setTextColor(bold?GREEN:0xff32423b);
        themedLabels.add(view);
        if(bold)view.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
        view.setPadding(6,12,6,10);box.addView(view);return view;
    }
    @Override protected void onSaveInstanceState(Bundle state) {
        state.putString("pickerEvent",pickerEvent);super.onSaveInstanceState(state);
    }
    private Button button(LinearLayout box,String label,android.view.View.OnClickListener click) {
        Button b = new Button(this); b.setMinHeight((int)(48*getResources().getDisplayMetrics().density)); b.setText(label); b.setAllCaps(false); b.setTextColor(Color.WHITE); b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(GREEN)); b.setOnClickListener(click); themedButtons.add(b); box.addView(b); return b;
    }
    @Override public void onNewIntent(Intent intent) {super.onNewIntent(intent);setIntent(intent);pair(intent);}
    private String event() {return prefs.getString("event","");}
    private String captureEvent(){return event().isEmpty()?"unpaired":event();}
    private File dir(String id) {return new File(getFilesDir(),id);}
    private File[] list(String id,String suffix) {
        File[] files = dir(id).listFiles((d,n)->n.endsWith(suffix));
        return files == null ? new File[0] : files;
    }
    private void pair(Intent intent) {
        Uri uri = intent.getData();
        if(uri==null)return;
        if("http".equals(uri.getScheme()) && "/photographer.html".equals(uri.getPath())) {
            String fragment=uri.getFragment();
            if(fragment==null || !fragment.matches("[0-9a-f]{32}/[0-9a-f]{64}")) {invalidQR();return;}
            String[] parts=fragment.split("/");
            String label=uri.getQueryParameter("prefix");
            String name=uri.getQueryParameter("name");
            uri=new Uri.Builder().scheme("qrphoto").authority("pair").appendPath(parts[0])
                .appendQueryParameter("key",parts[1]).appendQueryParameter("host","http://"+uri.getEncodedAuthority())
                .appendQueryParameter("prefix",label==null?"":label).appendQueryParameter("name",name==null?"":name).build();
        }
        if(!"qrphoto".equals(uri.getScheme()) || !"pair".equals(uri.getHost())){invalidQR();return;}
        String tag=uri.getQueryParameter("prefix");
        String name=uri.getQueryParameter("name");
        try {
            String id=uri.getLastPathSegment(), key=uri.getQueryParameter("key"), host=uri.getQueryParameter("host");
            URL url=new URL(host);
            if (id==null || !id.matches("[0-9a-f]{32}") || key==null || !key.matches("[0-9a-f]{64}")
                    || !url.getProtocol().equals("http") || !url.getHost().matches("[0-9.]+")
                    || !InetAddress.getByName(url.getHost()).isSiteLocalAddress() || url.getPort()<1
                    || !host.equals("http://"+url.getHost()+":"+url.getPort())) throw new IOException();
            if (prefs.contains(id+"key") && !key.equals(prefs.getString(id+"key",""))) throw new IOException();
            String eventLabel = name!=null && !name.isEmpty() && name.length()<=70 ? name :
                (tag!=null && tag.matches("[A-Z][A-Z0-9]{0,11}")?tag:id.substring(0,8));
            new AlertDialog.Builder(this).setTitle("Connect to event?")
                .setMessage(host+"\nEvent "+eventLabel)
                .setNegativeButton("Cancel",null).setPositiveButton("Pair",(d,w)->{
                    stopUSB();
                    offset=0;
                    prefs.edit().putString(id+"label",eventLabel).putString("event",id).putString(id+"key",key).putString(id+"host",host).commit();
                    message="Connected to event.";
                    applyTheme();
                    refresh();
                }).show();
        } catch(Exception e) {invalidQR();}
    }
    private void invalidQR() {
        Toast.makeText(this,"Scan a valid crew pass.",Toast.LENGTH_LONG).show();
    }
    private void setLabel(TextView view,String text) {
        if(!text.contentEquals(view.getText()))view.setText(text);
    }
    private void refresh() {
        String id=event();
        boolean paired=!id.isEmpty();
        disconnect.setVisibility(paired?View.VISIBLE:View.GONE);
        setLabel(status,paired?"Connected to "+prefs.getString(id+"label",id.substring(0,8)):"Camera station");
        for(View view:new View[]{filesButton,usbButton,summary,history,receiptTitle,cameraStatus,photographer,waiting,received,failed})
            view.setVisibility(View.VISIBLE);
        setLabel(usbButton,running?"Stop USB transfer":"Start USB transfer");
        int count=paired?receipts.count(id):0;
        newer.setVisibility(offset>0 && paired?View.VISIBLE:View.GONE);
        older.setVisibility(offset+20<count?View.VISIBLE:View.GONE);
        if(!paired)id="unpaired";
        setLabel(waiting, list(id,".jpg").length+"\nWaiting");
        setLabel(received, prefs.getInt(id+"count",0)+"\nReceived");
        setLabel(failed, receipts.failures(id)+"\nFailed");
        setLabel(summary,message.isEmpty() && !paired?"Select photos or start USB. Connect to an event when ready to send.":message);
        String rows=receipts.page(id,offset);
        if(rows.isEmpty())rows="No receipts yet.";
        if(!history.getText().toString().equals(rows))setLabel(history,rows);
    }
    private final Runnable ticker=new Runnable(){public void run(){if(active){refresh();handler.postDelayed(this,1500);}}};
    @Override public void onResume(){super.onResume();active=true;ticker.run();}
    @Override public void onPause(){active=false;handler.removeCallbacks(ticker);super.onPause();}
    @Override public void onDestroy(){stopUSB();network.shutdownNow();input.shutdown();super.onDestroy();}
    @Override protected void onActivityResult(int req,int result,Intent data) {
        super.onActivityResult(req,result,data);
        IntentResult scanResult=IntentIntegrator.parseActivityResult(req,result,data);
        if(scanResult!=null) {
            if(scanResult.getContents()!=null)pair(new Intent(Intent.ACTION_VIEW,Uri.parse(scanResult.getContents())));
            return;
        }
        if(req!=1 || result!=RESULT_OK || data==null) return;
        ArrayList<Uri> uris=new ArrayList<>();
        if(data.getClipData()!=null) for(int i=0;i<data.getClipData().getItemCount();i++) uris.add(data.getClipData().getItemAt(i).getUri());
        else if(data.getData()!=null) uris.add(data.getData());
        String id=pickerEvent==null||pickerEvent.isEmpty()?captureEvent():pickerEvent;
        if(uris.isEmpty())return;
        offset=0;
        message=uris.size()+" JPGs selected.";
        Toast.makeText(this,message,Toast.LENGTH_SHORT).show();
        refresh();
        input.execute(()->{
            for(Uri uri:uris) {
                String name="Selected JPG";
                try(Cursor c=getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
                    if(c!=null && c.moveToFirst() && c.getString(0)!=null)name=c.getString(0);
                } catch(RuntimeException ignored) {}
                try {
                    spool(id,name,file->{
                        try(InputStream in=getContentResolver().openInputStream(uri);OutputStream out=new FileOutputStream(file)){
                            if(in==null)throw new IOException("Could not open the file.");
                            copy(in,out,LIMIT);
                        }
                    });
                } catch(Exception e){message="Check the failed transfer receipt.";}
            }
        });
    }
    interface Writer {void write(File target) throws IOException;}
    void spool(String id,String name,Writer writer) throws IOException {
        String item=String.format(Locale.US,"%013d-%s.jpg",System.currentTimeMillis(),UUID.randomUUID());
        receipts.add(id,item,name);
        try {
            saveCapture(id,item,writer);
        } catch(IOException | RuntimeException e) {
            receipts.state(id,item,"Failed · "+e.getMessage()+" Select the JPG again.");
            throw e;
        }
    }
    private void saveCapture(String id,String item,Writer writer) throws IOException {
        File folder=dir(id);
        if(!folder.isDirectory() && !folder.mkdirs()) throw new IOException("Storage unavailable.");
        File tmp=File.createTempFile("capture",".part",folder);
        try {
            writer.write(tmp);
            if(tmp.length()==0 || tmp.length()>LIMIT) throw new IOException("Empty JPG or file exceeds 40 MiB.");
            receipts.state(id,item,"Waiting to send");
            File dest=new File(folder,item);
            if(!tmp.renameTo(dest)) throw new IOException("Could not save the queued file.");
        } finally {tmp.delete();}
    }
    private static void copy(InputStream in,OutputStream out,long limit) throws IOException {
        byte[] buf=new byte[65536]; long size=0; int n;
        while((n=in.read(buf))!=-1){size+=n;if(size>limit)throw new IOException("File size limit exceeded.");out.write(buf,0,n);}
    }
    private void sendNext() {
        String id=event();
        if(id.isEmpty())return;
        for(File pending:list("unpaired",".jpg")){
            File folder=dir(id); if(!folder.isDirectory()&&!folder.mkdirs()) return;
            if(pending.renameTo(new File(folder,pending.getName()))) receipts.movePending(id,pending.getName());
        }
        File[] files=list(id,".jpg");
        Arrays.sort(files);
        for(File file:files){
            if(!event().equals(id) || Thread.currentThread().isInterrupted())return;
            String item=file.getName();
            HttpURLConnection c=null;
            try {
                c=(HttpURLConnection)new URL(prefs.getString(id+"host","")+"/api/photographer/upload").openConnection();
                c.setInstanceFollowRedirects(false);
                c.setConnectTimeout(5000);c.setReadTimeout(60000);
                c.setRequestMethod("POST");c.setDoOutput(true);c.setFixedLengthStreamingMode(file.length());
                c.setRequestProperty("Content-Type","image/jpeg");
                c.setRequestProperty("Authorization","Bearer "+prefs.getString(id+"key",""));
                c.setRequestProperty("X-QR-Event",id);
                String creditedName = prefs.getString("photographer","");
                c.setRequestProperty("X-QR-Photographer",URLEncoder.encode(creditedName,"UTF-8").replace("+","%20"));
                if(!event().equals(id))return;
                c.connect();
                receipts.state(id,item,"Sending to laptop");
                try(InputStream in=new FileInputStream(file);OutputStream out=c.getOutputStream()){copy(in,out,LIMIT);}
                int code=c.getResponseCode();
                if(code==400 || code==413 || code==415){
                    if(!file.renameTo(new File(dir(id),file.getName().replace(".jpg",".failed"))))return;
                    String reason=code==413?"JPG exceeds the size limit.":"Invalid or unsupported image.";
                    receipts.state(id,item,"Failed · "+reason+" Select another JPG.");continue;
                }
                if(code!=200 && code!=201){message=code==403?"Scan the correct crew pass again.":"Laptop unavailable ("+code+").";receipts.state(id,item,"Waiting · "+message);return;}
                ByteArrayOutputStream reply=new ByteArrayOutputStream();
                try(InputStream in=c.getInputStream()){copy(in,reply,4096);}
                JSONObject ack=new JSONObject(reply.toString("UTF-8"));
                if(!id.equals(ack.getString("event")))throw new IOException("Event mismatch");
                String photoCode=ack.getString("code");
                if(!photoCode.matches("[A-Z][A-Z0-9]{0,11}-[0-9]{5,}"))throw new IOException("Invalid gallery code");
                receipts.state(id,item,(ack.optBoolean("duplicate")?"Already received · ":"Received by laptop · ")+photoCode);
                if(!file.delete())throw new IOException("Could not update queue");
                prefs.edit().putInt(id+"count",prefs.getInt(id+"count",0)+1).putString(id+"code",photoCode).commit();
                message="JPG received.";
            } catch(Exception e){message="Waiting for laptop. Retrying automatically."; receipts.state(id,item,message);return;}
            finally{if(c!=null)c.disconnect();}
        }
    }
    private void stopUSB(){
        running=false;
        if(camera!=null){camera.stop();camera=null;}
    }
    private void startUSB(){
        if(running){stopUSB();cameraStatus.setText("USB transfer stopped.");refresh();return;}
        String id=captureEvent();
        running=true;
        camera=new CameraReader(this,id);
        camera.start();
        refresh();
    }
    void cameraNote(CameraReader from,String text,boolean ended){
        runOnUiThread(()->{if(camera!=from)return;cameraStatus.setText(text);if(ended){running=false;camera=null;}refresh();});
    }
}
