package az.elvin.remote;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.widget.*;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import org.json.JSONArray;
import org.json.JSONObject;
import java.net.Inet4Address;
import java.io.File;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.atomic.AtomicInteger;

public class MainActivity extends Activity {
    private static final int BG=0xff08121e, PANEL=0xff16283a, BORDER=0xff304961, TEXT=0xffeff5ff, MUTED=0xff9fb4c9, ACCENT=0xff38d5ff;
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final AtomicInteger pending=new AtomicInteger();
    private final Handler handler=new Handler(Looper.getMainLooper());
    private PyObject core;
    private boolean busy=false, connected=false, destroyed=false;
    private LinearLayout root, controls;
    private TextView status;
    private EditText ip;
    private Spinner mode;
    private SharedPreferences prefs;
    private float swipeX,swipeY;
    private final String[] modes={"auto","encrypted","websocket"};

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs=getSharedPreferences("settings", MODE_PRIVATE);
        ScrollView scroll=new ScrollView(this); scroll.setFillViewport(true); scroll.setBackgroundColor(BG);
        root=vertical(); root.setPadding(dp(14),dp(12),dp(14),dp(18)); scroll.addView(root); setContentView(scroll);
        TextView title=label("ELVIN REMOTE",27,ACCENT); title.setTypeface(Typeface.DEFAULT,Typeface.BOLD); title.setLetterSpacing(.055f); root.addView(title);
        TextView subtitle=label("SAMSUNG J5550  •  LOCAL NETWORK",11,MUTED); subtitle.setLetterSpacing(.08f); root.addView(subtitle); space(root,10);
        status=label("●  Bağlantı qurulmayıb",14,MUTED); status.setMinHeight(dp(42)); status.setGravity(Gravity.CENTER_VERTICAL); root.addView(status);
        ip=new EditText(this); ip.setSingleLine(true); ip.setTextColor(TEXT); ip.setTextSize(17); ip.setHint("TV IPv4 ünvanı"); ip.setHintTextColor(MUTED); ip.setInputType(InputType.TYPE_CLASS_PHONE); ip.setText(prefs.getString("ip","")); ip.setPadding(dp(12),0,dp(12),0); ip.setBackground(shape(PANEL,BORDER,10)); root.addView(ip,new LinearLayout.LayoutParams(-1,dp(48)));
        mode=new Spinner(this); mode.setAdapter(new ArrayAdapter<String>(this,android.R.layout.simple_spinner_dropdown_item,new String[]{"Avtomatik protokol","J seriyası · PIN (8080/8000)","WebSocket · 8001"})); mode.setSelection(Math.max(0,Math.min(2,prefs.getInt("mode",0)))); root.addView(mode,new LinearLayout.LayoutParams(-1,dp(43)));
        LinearLayout connection=row(root); add(connection,"Qoşul",0xff104c64,()->connectTv()); add(connection,"TV axtar",PANEL,()->discover()); add(connection,"Diaqnostika",PANEL,()->diagnose());
        LinearLayout secondary=row(root); add(secondary,"Ayır",PANEL,()->operation("disconnect",new String[]{},()->connected=false)); add(secondary,"Cütləşməni sil",PANEL,()->forget()); space(root,9);
        controls=vertical(); root.addView(controls);
        section("ƏSAS İDARƏETMƏ"); LinearLayout main=row(controls); add(main,"⏻ SÖNDÜR",0xff8e283a,()->new AlertDialog.Builder(this).setTitle("Televizoru söndür?").setNegativeButton("Ləğv",null).setPositiveButton("Söndür",(d,w)->send("KEY_POWEROFF")).show()); key(main,"SOURCE","SOURCE"); key(main,"MUTE","MUTE");
        for(int n=1;n<=9;){LinearLayout r=row(controls); for(int k=0;k<3;k++,n++)key(r,Integer.toString(n),Integer.toString(n));}
        LinearLayout digits=row(controls); key(digits,"TTX","TTX_MIX");key(digits,"0","0");key(digits,"PRE-CH","PRECH");
        LinearLayout volume=row(controls); key(volume,"VOL +","VOLUP"); key(volume,"SMART HUB","CONTENTS",0xff104c64); key(volume,"CH +","CHUP");
        LinearLayout channel=row(controls); key(channel,"VOL −","VOLDOWN");key(channel,"MENU","MENU");key(channel,"CH −","CHDOWN");
        LinearLayout tools=row(controls);key(tools,"GUIDE","GUIDE");key(tools,"TOOLS","TOOLS");key(tools,"INFO","INFO");
        section("NAVİQASİYA"); LinearLayout up=row(controls); key(up,"CH LIST","CH_LIST");key(up,"▲","UP");key(up,"HOME","HOME");
        LinearLayout mid=row(controls); key(mid,"◀","LEFT");key(mid,"OK","ENTER",0xff104c64);key(mid,"▶","RIGHT");
        LinearLayout down=row(controls);key(down,"RETURN","RETURN");key(down,"▼","DOWN");key(down,"EXIT","EXIT");
        TextView pad=label("JEST PANELİ\nSürüşdür: istiqamət   •   Toxun: OK",15,MUTED); pad.setGravity(Gravity.CENTER); pad.setBackground(shape(0xff102334,BORDER,13)); LinearLayout.LayoutParams pp=new LinearLayout.LayoutParams(-1,dp(82));pp.setMargins(0,dp(5),0,dp(8));controls.addView(pad,pp);
        pad.setOnTouchListener((v,e)->{switch(e.getActionMasked()){case MotionEvent.ACTION_DOWN:swipeX=e.getX();swipeY=e.getY();return true;case MotionEvent.ACTION_UP:float x=e.getX()-swipeX,y=e.getY()-swipeY;if(Math.max(Math.abs(x),Math.abs(y))<dp(22)){v.performClick();send("KEY_ENTER");}else{send(Math.abs(x)>Math.abs(y)?(x>0?"KEY_RIGHT":"KEY_LEFT"):(y>0?"KEY_DOWN":"KEY_UP"));}return true;case MotionEvent.ACTION_CANCEL:return true;default:return true;}});
        LinearLayout colors=row(controls);key(colors,"A","RED",0xff933447);key(colors,"B","GREEN",0xff246e49);key(colors,"C","YELLOW",0xff81631e);key(colors,"D","BLUE",0xff2a5f9d);
        section("MULTİMEDİA");LinearLayout media=row(controls);key(media,"⏪","REWIND");key(media,"▶","PLAY");key(media,"Ⅱ","PAUSE");key(media,"■","STOP");key(media,"⏩","FF");
        LinearLayout rec=row(controls);key(rec,"REC","REC");key(rec,"P.SIZE","PICTURE_SIZE");key(rec,"SUBT.","CAPTION");
        section("ƏLAVƏ DÜYMƏLƏR");LinearLayout extra=row(controls);key(extra,"P.MODE","PMODE");key(extra,"S.MODE","SOUND_MODE");key(extra,"E-MANUAL","E_MANUAL");
        LinearLayout input=row(controls);key(input,"HDMI","HDMI");key(input,"TV","TV");key(input,"DTV","DTV");
        LinearLayout additional=row(controls);key(additional,"AD","AD");key(additional,"SEARCH","SEARCH");key(additional,"EXTRA","EXTRA");
        space(root,8);TextView foot=label("v1.0.1 alpha  •  Reklamsız  •  Yalnız lokal şəbəkə\nJest paneli istiqamət düymələrini emulyasiya edir. Bütün TV düymələrinin faktiki uyğunluğu sınaq tələb edir.",12,MUTED);root.addView(foot);
    }
    private int dp(float v){return Math.round(v*getResources().getDisplayMetrics().density);}
    private LinearLayout vertical(){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);return l;}
    private LinearLayout row(LinearLayout parent){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.HORIZONTAL);l.setGravity(Gravity.CENTER);parent.addView(l,new LinearLayout.LayoutParams(-1,-2));return l;}
    private TextView label(String s,int size,int color){TextView v=new TextView(this);v.setText(s);v.setTextColor(color);v.setTextSize(size);return v;}
    private void space(LinearLayout l,int n){View v=new View(this);l.addView(v,new LinearLayout.LayoutParams(1,dp(n)));}
    private void section(String s){TextView t=label(s,11,MUTED);t.setLetterSpacing(.09f);t.setPadding(dp(3),dp(13),0,dp(5));controls.addView(t);}
    private GradientDrawable shape(int c,int stroke,int radius){GradientDrawable g=new GradientDrawable();g.setColor(c);g.setCornerRadius(dp(radius));g.setStroke(dp(1),stroke);return g;}
    private void add(LinearLayout r,String text,int color,Runnable action){Button b=new Button(this);b.setText(text);b.setTextColor(TEXT);b.setAllCaps(false);b.setTextSize(text.length()>10?11:14);b.setTypeface(Typeface.DEFAULT,Typeface.BOLD);b.setPadding(dp(2),0,dp(2),0);b.setMinWidth(0);b.setMinimumWidth(0);b.setMinHeight(0);b.setMinimumHeight(0);b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x4038d5ff),shape(color,BORDER,10),null));LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0,dp(47),1);p.setMargins(dp(3),dp(3),dp(3),dp(3));r.addView(b,p);b.setOnClickListener(v->action.run());}
    private void key(LinearLayout r,String label,String suffix){key(r,label,suffix,PANEL);}
    private void key(LinearLayout r,String label,String suffix,int color){add(r,label,color,()->send("KEY_"+suffix));}
    private String host(){return ip.getText().toString().trim();}
    private void show(String message,boolean ok){if(destroyed)return;status.setText((ok?"●  ":"○  ")+message);status.setTextColor(ok?ACCENT:0xffffad9f);}
    private PyObject core(){if(core==null){if(!Python.isStarted())Python.start(new AndroidPlatform(getApplicationContext()));core=Python.getInstance().getModule("remote_core").callAttr("Controller",new File(getFilesDir(),"pairing.json").getAbsolutePath());}return core;}
    private interface Result {void accept(JSONObject obj) throws Exception;}
    private void submit(String name,String[] args,Result result){worker.execute(()->{JSONObject response;try{Object[] params=args;response=new JSONObject(core().callAttr(name,params).toString());}catch(Exception e){response=new JSONObject();try{response.put("ok",false).put("message","Proqram xətası: "+e.getClass().getSimpleName());}catch(Exception ignored){}}final JSONObject payload=response;handler.post(()->{if(!destroyed){try{result.accept(payload);}catch(Exception e){show("Cavab emal olunmadı.",false);busy=false;}}});});}
    private void connectTv(){if(busy)return;String h=host();int index=mode.getSelectedItemPosition();prefs.edit().putString("ip",h).putInt("mode",index).apply();busy=true;connected=false;show("Qoşulur… TV-də icazə bildirişini yoxla.",true);submit("connect",new String[]{h,modes[index]},obj->{busy=false;show(obj.optString("message"),obj.optBoolean("ok"));if(obj.optBoolean("pin")){promptPin();}else{connected=obj.optBoolean("ok");}});}
    private void promptPin(){EditText edit=new EditText(this);edit.setSingleLine(true);edit.setInputType(InputType.TYPE_CLASS_NUMBER|InputType.TYPE_NUMBER_VARIATION_PASSWORD);edit.setHint("4 rəqəm");AlertDialog d=new AlertDialog.Builder(this).setTitle("TV-də görünən PIN").setMessage("PIN yalnız bu telefonda istifadə olunur.").setView(edit).setNegativeButton("Ləğv",(a,b)->{operation("disconnect",new String[]{},()->connected=false);}).setPositiveButton("Təsdiqlə",null).create();d.setOnShowListener(x->d.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{String pin=edit.getText().toString();if(!pin.matches("[0-9]{4}")){edit.setError("4 rəqəm daxil et");return;}d.dismiss();busy=true;show("PIN yoxlanılır…",true);submit("pin",new String[]{pin},obj->{busy=false;show(obj.optString("message"),obj.optBoolean("ok"));connected=obj.optBoolean("ok")&&!obj.optBoolean("pin");if(obj.optBoolean("pin"))promptPin();});}));d.show();}
    private void send(String key){if(busy||!connected){show("Əvvəlcə Qoşul düyməsini bas.",false);return;}if(pending.get()>=12)return;pending.incrementAndGet();submit("key",new String[]{key},obj->{pending.decrementAndGet();show(obj.optString("message"),obj.optBoolean("ok"));if(!obj.optBoolean("ok")&&!obj.optBoolean("recoverable"))connected=false;});}
    private void operation(String name,String[] args,Runnable success){if(busy)return;busy=true;show("İcra olunur…",true);submit(name,args,obj->{busy=false;show(obj.optString("message"),obj.optBoolean("ok"));if(obj.optBoolean("ok")&&success!=null)success.run();});}
    private void diagnose(){operation("diagnose",new String[]{host()},null);}
    private void forget(){new AlertDialog.Builder(this).setTitle("Cütləşməni sil?").setMessage("Yalnız bu tətbiqin telefonda saxladığı sessiya silinəcək.").setNegativeButton("Ləğv",null).setPositiveButton("Sil",(d,w)->operation("forget",new String[]{host()},()->connected=false)).show();}
    private String wifiIp(){ConnectivityManager c=(ConnectivityManager)getSystemService(Context.CONNECTIVITY_SERVICE);if(c==null)return null;for(Network n:c.getAllNetworks()){NetworkCapabilities nc=c.getNetworkCapabilities(n);if(nc==null||!nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI))continue;LinkProperties lp=c.getLinkProperties(n);if(lp==null)continue;for(LinkAddress a:lp.getLinkAddresses())if(a.getAddress() instanceof Inet4Address)return a.getAddress().getHostAddress();}return null;}
    private void discover(){if(busy)return;String local=wifiIp();if(local==null){show("Wi-Fi IPv4 tapılmadı. TV ünvanını əl ilə yaz.",false);return;}busy=true;show("Yerli /24 şəbəkəsində Samsung TV axtarılır…",true);submit("discover",new String[]{local},obj->{busy=false;show(obj.optString("message"),obj.optBoolean("ok"));JSONArray list=obj.optJSONArray("devices");if(list==null||list.length()==0)return;String[] items=new String[list.length()];String[] ips=new String[list.length()];for(int i=0;i<list.length();i++){JSONObject t=list.getJSONObject(i);ips[i]=t.getString("ip");items[i]=t.optString("name")+" — "+ips[i];}new AlertDialog.Builder(this).setTitle("Televizoru seç").setItems(items,(d,which)->{ip.setText(ips[which]);prefs.edit().putString("ip",ips[which]).apply();connected=false;show("TV seçildi. Qoşul düyməsinə bas.",true);}).show();});}
    @Override protected void onDestroy(){destroyed=true;worker.execute(()->{if(core!=null){try{core.callAttr("shutdown");}catch(Exception ignored){}}});worker.shutdown();super.onDestroy();}
}
