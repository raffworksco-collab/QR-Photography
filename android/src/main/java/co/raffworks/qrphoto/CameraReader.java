package co.raffworks.qrphoto;

import android.app.PendingIntent;
import android.content.*;
import android.hardware.usb.*;
import android.mtp.*;
import android.os.Build;
import java.io.*;
import java.util.*;

final class CameraReader {
    private final Sender app;
    private final String event;
    private final UsbManager usb;
    private volatile boolean stopped;
    private BroadcastReceiver receiver;
    private Thread worker;

    CameraReader(Sender app,String event){
        this.app=app;this.event=event;
        usb=(UsbManager)app.getSystemService(Context.USB_SERVICE);
    }
    void start(){
        for(UsbDevice device:usb.getDeviceList().values()){
            boolean supported=false;
            for(int i=0;i<device.getInterfaceCount();i++)
                if(device.getInterface(i).getInterfaceClass()==UsbConstants.USB_CLASS_STILL_IMAGE) supported=true;
            if(!supported)continue;
            if(usb.hasPermission(device)){launch(device);return;}
            String action=app.getPackageName()+".USB."+UUID.randomUUID();
            receiver=new BroadcastReceiver(){public void onReceive(Context ctx,Intent result){
                unregister();
                if(!stopped && usb.hasPermission(device))launch(device);
                else app.cameraNote(CameraReader.this,"Akses USB tidak diberikan.",true);
            }};
            IntentFilter filter=new IntentFilter(action);
            if(Build.VERSION.SDK_INT>=33)app.registerReceiver(receiver,filter,Context.RECEIVER_NOT_EXPORTED);
            else app.registerReceiver(receiver,filter);
            Intent callback=new Intent(action).setPackage(app.getPackageName());
            usb.requestPermission(device,PendingIntent.getBroadcast(app,0,callback,PendingIntent.FLAG_IMMUTABLE));
            return;
        }
        app.cameraNote(this,"Kamera PTP/MTP belum dijumpai. Semak kabel data OTG dan mod USB kamera.",true);
    }
    private void unregister(){if(receiver!=null){app.unregisterReceiver(receiver);receiver=null;}}
    void stop(){stopped=true;unregister();if(worker!=null)worker.interrupt();}
    private void launch(UsbDevice device){
        worker=new Thread(()->read(device),"camera-transfer");
        worker.start();
    }
    private void read(UsbDevice device){
        String end="Transfer USB dihentikan.";
        try{
            UsbDeviceConnection conn=usb.openDevice(device);
            if(conn==null)throw new IOException("Tak dapat buka sambungan USB.");
            MtpDevice mtp=new MtpDevice(device);
            try{
                if(!mtp.open(conn))throw new IOException("Kamera tidak membuka sesi PTP/MTP.");
                Set<Integer> known=new HashSet<>();
                boolean first=true;
                while(!stopped){
                    int[] cards=mtp.getStorageIds();
                    if(cards==null || cards.length==0)throw new IOException("Kad kamera tidak tersedia.");
                    for(int card:cards){
                        int[] handles=mtp.getObjectHandles(card,0,0);
                        if(handles==null)throw new IOException("Kamera tidak memberi senarai gambar.");
                        for(int handle:handles){
                            if(stopped)return;
                            if(first){known.add(handle);continue;}
                            if(known.contains(handle))continue;
                            MtpObjectInfo info=mtp.getObjectInfo(handle);
                            if(info==null)continue;
                            String name=info.getName()==null?"":info.getName().toLowerCase(Locale.ROOT);
                            if(name.endsWith(".jpg") || name.endsWith(".jpeg") || info.getFormat()==0x3801){
                                long length=info.getCompressedSizeLong();
                                if(length==0)continue;
                                if(length>40L*1024*1024)throw new IOException("JPG melebihi 40 MiB: "+name);
                                app.spool(event,info.getName(),file->{
                                    if(!mtp.importFile(handle,file.getAbsolutePath()) || file.length()!=length)
                                        throw new IOException("Bacaan JPG tidak lengkap: "+name);
                                });
                            }
                            known.add(handle);
                        }
                    }
                    if(first){first=false;app.cameraNote(this,"USB sedia. Boleh mula shoot JPG sekarang.",false);}
                    Thread.sleep(1600);
                }
            } finally {mtp.close();conn.close();}
        } catch(InterruptedException e){Thread.currentThread().interrupt();}
          catch(Exception e){end="Transfer USB berhenti. "+e.getMessage()+" Semak gambar terakhir pada kad sebelum sambung.";}
        finally {app.cameraNote(this,end,true);}
    }
}
