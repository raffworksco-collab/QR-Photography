package co.raffworks.qrphoto;

import android.content.Context;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.sqlite.*;

final class Receipts extends SQLiteOpenHelper {
    Receipts(Context context) { super(context,"receipts.sqlite",null,1); }
    @Override public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE receipts(event TEXT, item TEXT, name TEXT, state TEXT, PRIMARY KEY(event,item))");
    }
    @Override public void onUpgrade(SQLiteDatabase db,int from,int to) {}
    void movePending(String event,String item){
        ContentValues values=new ContentValues();values.put("event",event);
        getWritableDatabase().update("receipts",values,"event=? AND item=?",new String[]{"unpaired",item});
    }
    void add(String event,String item,String name) {
        ContentValues values = new ContentValues();
        values.put("event",event); values.put("item",item); values.put("name",name); values.put("state","Preparing JPG");
        getWritableDatabase().insertOrThrow("receipts",null,values);
    }
    void state(String event,String item,String state) {
        ContentValues value = new ContentValues(); value.put("state",state);
        getWritableDatabase().update("receipts",value,"event=? AND item=?",new String[]{event,item});
    }
    String page(String event,int offset) {
        StringBuilder rows = new StringBuilder();
        try(Cursor c = getReadableDatabase().rawQuery("SELECT name,state FROM receipts WHERE event=? ORDER BY rowid DESC LIMIT 20 OFFSET ?",new String[]{event,String.valueOf(offset)})) {
            while(c.moveToNext()) {
                if(rows.length()>0)rows.append("\n\n");
                rows.append(c.getString(0)).append("\n").append(c.getString(1));
            }
        }
        return rows.toString();
    }
    int failures(String event) {
        try(Cursor cursor=getReadableDatabase().rawQuery("SELECT count(*) FROM receipts WHERE event=? AND (state LIKE 'Failed%' OR state LIKE 'Gagal%')",new String[]{event})) {
            cursor.moveToFirst();
            return cursor.getInt(0);
        }
    }
    int count(String event) {
        try(Cursor c=getReadableDatabase().rawQuery("SELECT count(*) FROM receipts WHERE event=?",new String[]{event})) {
            c.moveToFirst();return c.getInt(0);
        }
    }
}
