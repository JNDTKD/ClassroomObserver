package com.classroomobserver.teacher;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.content.res.ColorStateList;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputFilter;
import android.text.InputType;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Teacher-side thin client for the Windows Classroom Observer host.
 * No vision models run on the phone; it uses the host's /api/v1 teacher API.
 * The teacher credential is only used to exchange for a bearer token; the
 * password is never persisted.
 */
public class MainActivity extends Activity {
    private static final String TAG = "TeacherApp";
    private static final String PREFS = "teacher_client";
    private static final String DEFAULT_PORT = "8765";
    private static final int REQ_QR_SCAN = 1001;
    // Brand palette kept as constants so the whole app stays consistent.
    private static final int C_BG = Color.rgb(243, 246, 251);
    private static final int C_PRIMARY = Color.rgb(43, 104, 224);
    private static final int C_PRIMARY_DARK = Color.rgb(22, 58, 107);
    private static final int C_PRIMARY_SOFT = Color.rgb(232, 241, 255);
    private static final int C_TEXT = Color.rgb(23, 32, 51);
    private static final int C_MUTED = Color.rgb(98, 112, 132);
    private static final int C_BORDER = Color.rgb(216, 226, 240);
    private static final int C_SUCCESS = Color.rgb(29, 154, 108);
    private static final int C_WARNING = Color.rgb(217, 130, 43);
    private static final int C_DANGER = Color.rgb(214, 69, 69);

    private SharedPreferences prefs;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ScheduledExecutorService scheduler = Executors.newScheduledThreadPool(3);
    private final AtomicBoolean stateBusy = new AtomicBoolean(false);
    private final AtomicBoolean imageBusy = new AtomicBoolean(false);
    private ScheduledFuture<?> stateFuture;
    private ScheduledFuture<?> imageFuture;

    private EditText hostEdit, portEdit, nameEdit, passwordEdit, inviteEdit;
    private Button loginBtn, scanBtn, manualPairBtn;
    private TextView loginMessage, connectionView, statusView, eventsHeader;
    private LinearLayout loginPanel, dashboardPanel, eventsContainer;
    private ImageView liveImage;
    private Button startBtn, stopBtn, alertsBtn, refreshBtn, logoutBtn;
    private CheckBox cleanCheck;

    private volatile boolean loggedIn = false;
    private volatile boolean paused = false;
    private volatile String token = "";
    private volatile String baseUrl = "";
    private volatile String userName = "";
    private volatile String userRole = "";
    private volatile boolean lastAlerts = true;
    private volatile boolean lastRunning = false;
    private boolean largeImage = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().setStatusBarColor(C_PRIMARY_DARK);
        getWindow().setNavigationBarColor(C_BG);
        buildUi();
        loadSavedFields();

        token = prefs.getString("token", "");
        if (!token.isEmpty() && !buildBaseUrlFromFields()) {
            token = "";
        }
        if (!token.isEmpty()) {
            loggedIn = true;
            userName = prefs.getString("name", "");
            userRole = prefs.getString("role", "");
            showDashboard();
            refreshStateNow();
            refreshImageNow();
        } else {
            showLogin("请连接 Windows 教师主机并登录。");
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        paused = false;
        if (loggedIn) {
            startPolling();
            refreshStateNow();
            refreshImageNow();
        }
    }

    @Override
    protected void onPause() {
        paused = true;
        stopPolling();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        stopPolling();
        scheduler.shutdownNow();
        super.onDestroy();
    }

    // ------------------------------------------------------------------ UI
    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    private TextView label(String text, float sp) {
        TextView v = new TextView(this);
        v.setText(text);
        v.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        v.setTextColor(C_TEXT);
        return v;
    }

    private TextView fieldLabel(String text) {
        TextView v = label(text, 12);
        v.setTextColor(C_MUTED);
        v.setPadding(0, dp(8), 0, dp(4));
        return v;
    }

    private GradientDrawable background(int color, int radiusDp, int strokeColor, int strokeDp) {
        GradientDrawable g = new GradientDrawable();
        g.setShape(GradientDrawable.RECTANGLE);
        g.setColor(color);
        g.setCornerRadius(dp(radiusDp));
        if (strokeDp > 0) g.setStroke(dp(strokeDp), strokeColor);
        return g;
    }

    private RippleDrawable ripple(int color, int radiusDp, int strokeColor, int strokeDp) {
        GradientDrawable content = background(color, radiusDp, strokeColor, strokeDp);
        return new RippleDrawable(ColorStateList.valueOf(Color.argb(45, 255, 255, 255)), content, null);
    }

    private EditText edit(String hint, String value) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setText(value);
        e.setSingleLine(true);
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        e.setTextColor(C_TEXT);
        e.setHintTextColor(Color.rgb(150, 160, 175));
        e.setBackground(background(Color.WHITE, 12, C_BORDER, 1));
        e.setPadding(dp(12), dp(10), dp(12), dp(10));
        return e;
    }

    private LinearLayout card() {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setBackground(background(Color.WHITE, 18, C_BORDER, 1));
        c.setPadding(dp(16), dp(16), dp(16), dp(16));
        c.setElevation(dp(2));
        return c;
    }

    private Button styleButton(String text, int fill, int textColor, int strokeColor, int strokeDp, Runnable action) {
        Button b = new Button(this);
        b.setText(text);
        b.setTextColor(textColor);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setMinHeight(dp(46));
        b.setPadding(dp(10), dp(8), dp(10), dp(8));
        b.setBackground(ripple(fill, 12, strokeColor, strokeDp));
        b.setBackgroundTintList(null);
        b.setOnClickListener(v -> action.run());
        return b;
    }

    private Button primaryButton(String text, Runnable action) {
        return styleButton(text, C_PRIMARY, Color.WHITE, C_PRIMARY, 0, action);
    }

    private Button softButton(String text, Runnable action) {
        return styleButton(text, C_PRIMARY_SOFT, C_PRIMARY, C_PRIMARY, 0, action);
    }

    private Button ghostButton(String text, Runnable action) {
        return styleButton(text, Color.WHITE, C_TEXT, C_BORDER, 1, action);
    }

    private Button dangerOutlineButton(String text, Runnable action) {
        return styleButton(text, Color.WHITE, C_DANGER, Color.rgb(240, 190, 190), 1, action);
    }

    private Button button(String text, Runnable action) {
        return ghostButton(text, action);
    }

    private LinearLayout row(View... children) {
        LinearLayout r = new LinearLayout(this);
        r.setOrientation(LinearLayout.HORIZONTAL);
        r.setGravity(Gravity.CENTER_VERTICAL);
        for (View c : children) {
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            lp.setMargins(dp(4), dp(4), dp(4), dp(4));
            r.addView(c, lp);
        }
        return r;
    }

    private void buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(C_BG);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(root);

        // Brand header (full-bleed) with a simple blue gradient.
        GradientDrawable headerBg = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                new int[]{Color.rgb(18, 45, 85), C_PRIMARY});
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.VERTICAL);
        header.setBackground(headerBg);
        header.setPadding(dp(22), dp(26), dp(22), dp(22));
        root.addView(header, new LinearLayout.LayoutParams(-1, -2));

        TextView title = label("课堂观察教师端", 25);
        title.setTextColor(Color.WHITE);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        header.addView(title);

        TextView sub = label("连接课堂 · 即时提醒 · 教师确认", 13);
        sub.setTextColor(Color.rgb(213, 228, 255));
        sub.setPadding(0, dp(4), 0, dp(12));
        header.addView(sub);

        TextView chip = label("仅限校园内网  ·  API v1", 11);
        chip.setTextColor(Color.rgb(225, 237, 255));
        chip.setBackground(background(Color.argb(42, 255, 255, 255), 20, 0, 0));
        chip.setPadding(dp(11), dp(5), dp(11), dp(5));
        header.addView(chip, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, -2));

        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(16), dp(16), dp(16), dp(34));
        root.addView(content, new LinearLayout.LayoutParams(-1, -2));

        // -------- login panel --------
        loginPanel = card();
        content.addView(loginPanel, new LinearLayout.LayoutParams(-1, -2));

        TextView loginTitle = label("连接 Windows 教师主机", 18);
        loginTitle.setTypeface(Typeface.DEFAULT_BOLD);
        loginPanel.addView(loginTitle);
        TextView loginSub = label("手机只作为教师控制端；识别仍在教室 PC 上运行。", 12);
        loginSub.setTextColor(C_MUTED);
        loginSub.setPadding(0, dp(4), 0, dp(2));
        loginPanel.addView(loginSub);

        scanBtn = primaryButton("扫码配对", this::startQrScan);
        manualPairBtn = ghostButton("输入配对码", this::showManualPairDialog);
        loginPanel.addView(row(scanBtn, manualPairBtn), new LinearLayout.LayoutParams(-1, -2));
        TextView pairHint = label("扫描电脑端「设置 → 手机扫码配对」生成的二维码，自动登录教师账号；也可以手动输入二维码下方的 8 位配对码。", 12);
        pairHint.setTextColor(C_MUTED);
        pairHint.setPadding(dp(2), dp(2), dp(2), dp(4));
        loginPanel.addView(pairHint, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout hostPortRow = new LinearLayout(this);
        hostPortRow.setOrientation(LinearLayout.HORIZONTAL);
        hostPortRow.setGravity(Gravity.BOTTOM);

        LinearLayout hostBox = new LinearLayout(this);
        hostBox.setOrientation(LinearLayout.VERTICAL);
        hostBox.addView(fieldLabel("主机地址（模拟器连本机用 10.0.2.2；真机填教室 PC 的局域网 IP）"));
        hostEdit = edit("192.168.1.100", prefs.getString("host", "10.0.2.2"));
        hostEdit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        hostBox.addView(hostEdit, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout.LayoutParams hostLp = new LinearLayout.LayoutParams(0, -2, 2.2f);
        hostLp.setMargins(0, 0, dp(8), 0);
        hostPortRow.addView(hostBox, hostLp);

        LinearLayout portBox = new LinearLayout(this);
        portBox.setOrientation(LinearLayout.VERTICAL);
        portBox.addView(fieldLabel("端口"));
        portEdit = edit("8765", prefs.getString("port", DEFAULT_PORT));
        portEdit.setInputType(InputType.TYPE_CLASS_NUMBER);
        portBox.addView(portEdit, new LinearLayout.LayoutParams(-1, -2));
        hostPortRow.addView(portBox, new LinearLayout.LayoutParams(0, -2, 1f));
        loginPanel.addView(hostPortRow, new LinearLayout.LayoutParams(-1, -2));

        loginPanel.addView(fieldLabel("教师姓名（管理员或受邀教师）"));
        nameEdit = edit("张老师", prefs.getString("name", ""));
        loginPanel.addView(nameEdit, new LinearLayout.LayoutParams(-1, -2));

        loginPanel.addView(fieldLabel("密码（管理员登录用；受邀教师可改用邀请码，密码不保存）"));
        passwordEdit = edit("至少 8 位", "");
        passwordEdit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        loginPanel.addView(passwordEdit, new LinearLayout.LayoutParams(-1, -2));

        loginPanel.addView(fieldLabel("邀请码（可选，填了则按邀请码登录）"));
        inviteEdit = edit("ABCD-EFGH", "");
        inviteEdit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS);
        loginPanel.addView(inviteEdit, new LinearLayout.LayoutParams(-1, -2));

        loginBtn = primaryButton("连接并登录", this::doLogin);
        LinearLayout.LayoutParams loginBtnLp = new LinearLayout.LayoutParams(-1, dp(52));
        loginBtnLp.setMargins(0, dp(14), 0, dp(8));
        loginPanel.addView(loginBtn, loginBtnLp);

        TextView note = label("只允许校园内网 HTTP。App 不保存密码，只保存登录返回的 token（有效期与主机设置一致）。", 12);
        note.setTextColor(Color.rgb(125, 91, 25));
        note.setBackground(background(Color.rgb(255, 249, 232), 12, 0, 0));
        note.setPadding(dp(12), dp(9), dp(12), dp(9));
        loginPanel.addView(note, new LinearLayout.LayoutParams(-1, -2));

        loginMessage = label("", 13);
        loginMessage.setTextColor(C_DANGER);
        loginMessage.setPadding(dp(2), dp(8), dp(2), 0);
        loginPanel.addView(loginMessage, new LinearLayout.LayoutParams(-1, -2));

        // -------- dashboard --------
        dashboardPanel = new LinearLayout(this);
        dashboardPanel.setOrientation(LinearLayout.VERTICAL);
        dashboardPanel.setVisibility(View.GONE);
        content.addView(dashboardPanel, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout statusCard = card();
        connectionView = label("", 12);
        connectionView.setTextColor(C_MUTED);
        statusCard.addView(connectionView);
        statusView = label("连接中…", 15);
        statusView.setTextColor(C_TEXT);
        statusView.setBackground(background(Color.rgb(247, 250, 255), 12, 0, 0));
        statusView.setPadding(dp(12), dp(11), dp(12), dp(11));
        LinearLayout.LayoutParams statusLp = new LinearLayout.LayoutParams(-1, -2);
        statusLp.setMargins(0, dp(8), 0, 0);
        statusCard.addView(statusView, statusLp);
        dashboardPanel.addView(statusCard, new LinearLayout.LayoutParams(-1, -2));

        TextView liveTitle = label("实时画面", 16);
        liveTitle.setTypeface(Typeface.DEFAULT_BOLD);
        liveTitle.setPadding(dp(2), dp(16), 0, dp(6));
        dashboardPanel.addView(liveTitle);

        LinearLayout liveCard = new LinearLayout(this);
        liveCard.setOrientation(LinearLayout.VERTICAL);
        liveCard.setBackground(background(Color.rgb(14, 20, 32), 16, 0, 0));
        liveCard.setClipToOutline(true);

        liveImage = new ImageView(this);
        liveImage.setAdjustViewBounds(false);
        liveImage.setScaleType(ImageView.ScaleType.FIT_CENTER);
        liveImage.setContentDescription("实时画面，点击切换大图");
        liveImage.setOnClickListener(v -> toggleImageSize());
        LinearLayout.LayoutParams imageLp = new LinearLayout.LayoutParams(-1, dp(300));
        liveCard.addView(liveImage, imageLp);
        liveCard.setOnClickListener(v -> toggleImageSize());
        dashboardPanel.addView(liveCard, new LinearLayout.LayoutParams(-1, -2));
        liveImage.setTag(liveCard);

        cleanCheck = new CheckBox(this);
        cleanCheck.setText("干净画面（隐藏座位框和提醒标记）");
        cleanCheck.setTextColor(C_TEXT);
        cleanCheck.setButtonTintList(ColorStateList.valueOf(C_PRIMARY));
        cleanCheck.setChecked(prefs.getBoolean("clean", false));
        cleanCheck.setPadding(dp(2), dp(7), dp(2), dp(5));
        cleanCheck.setOnCheckedChangeListener((b, checked) -> {
            prefs.edit().putBoolean("clean", checked).apply();
            refreshImageNow();
        });
        dashboardPanel.addView(cleanCheck, new LinearLayout.LayoutParams(-1, -2));

        startBtn = primaryButton("开始观察", this::startSession);
        stopBtn = dangerOutlineButton("停止观察", this::stopSession);
        alertsBtn = softButton("暂停提醒", this::toggleAlerts);
        dashboardPanel.addView(row(startBtn, stopBtn, alertsBtn));

        refreshBtn = ghostButton("刷新", () -> {
            refreshStateNow();
            refreshImageNow();
        });
        logoutBtn = ghostButton("退出登录", this::logout);
        dashboardPanel.addView(row(refreshBtn, logoutBtn));

        eventsHeader = label("事件", 16);
        eventsHeader.setTypeface(Typeface.DEFAULT_BOLD);
        eventsHeader.setPadding(dp(2), dp(14), 0, dp(7));
        dashboardPanel.addView(eventsHeader);
        eventsContainer = new LinearLayout(this);
        eventsContainer.setOrientation(LinearLayout.VERTICAL);
        dashboardPanel.addView(eventsContainer, new LinearLayout.LayoutParams(-1, -2));

        TextView footer = label("教师端 0.3.0 正式版 · 事件仅作为教师复核线索，不作为处分依据", 11);
        footer.setTextColor(C_MUTED);
        footer.setPadding(dp(4), dp(18), dp(4), 0);
        content.addView(footer, new LinearLayout.LayoutParams(-1, -2));

        setContentView(scroll);
    }

    private void toggleImageSize() {
        largeImage = !largeImage;
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) liveImage.getLayoutParams();
        lp.height = dp(largeImage ? 560 : 300);
        liveImage.setLayoutParams(lp);
        Toast.makeText(MainActivity.this, largeImage ? "点击画面还原" : "点击画面放大", Toast.LENGTH_SHORT).show();
    }
    private void loadSavedFields() {
        if (prefs.getString("host", "").isEmpty()) hostEdit.setText("10.0.2.2");
        if (prefs.getString("port", "").isEmpty()) portEdit.setText(DEFAULT_PORT);
    }

    private void showLogin(String message) {
        if (!isUiThread()) { ui.post(() -> showLogin(message)); return; }
        loggedIn = false;
        stopPolling();
        loginPanel.setVisibility(View.VISIBLE);
        dashboardPanel.setVisibility(View.GONE);
        loginMessage.setText(message == null ? "" : message);
        loginBtn.setEnabled(true);
        loginBtn.setText("连接并登录");
    }

    private void showDashboard() {
        runOnUiThread(() -> {
            loginPanel.setVisibility(View.GONE);
            dashboardPanel.setVisibility(View.VISIBLE);
            connectionView.setText("已连接  " + baseUrl + "  ·  " + userName + " (" + userRole + ")");
        });
    }

    private boolean isUiThread() {
        return Looper.myLooper() == Looper.getMainLooper();
    }

    // -------------------------------------------------------------- networking
    private boolean buildBaseUrlFromFields() {
        String h = hostEdit.getText().toString().trim();
        String p = portEdit.getText().toString().trim();
        if (h.isEmpty()) return false;
        if (h.startsWith("http://")) h = h.substring(7);
        if (h.startsWith("https://")) h = h.substring(8);
        int slash = h.indexOf('/');
        if (slash >= 0) h = h.substring(0, slash);
        // Allow "host:port" in the host field as well.
        if (!h.contains("]")) {
            int colon = h.lastIndexOf(':');
            if (colon > 0 && h.substring(colon + 1).matches("\\d+")) {
                if (p.isEmpty() || p.equals(DEFAULT_PORT)) p = h.substring(colon + 1);
                h = h.substring(0, colon);
            }
        }
        if (h.isEmpty()) return false;
        try {
            if (p.isEmpty()) p = DEFAULT_PORT;
            int port = Integer.parseInt(p);
            if (port < 1 || port > 65535) return false;
            baseUrl = "http://" + h + ":" + port;
            return true;
        } catch (NumberFormatException e) {
            return false;
        }
    }

    private final class ApiResult {
        final int code;
        final String body;
        final JSONObject json;
        ApiResult(int code, String body, JSONObject json) {
            this.code = code;
            this.body = body;
            this.json = json;
        }
    }

    private ApiResult requestJson(String method, String path, JSONObject body, boolean withAuth) throws IOException {
        URL url = new URL(baseUrl + path);
        HttpURLConnection c = (HttpURLConnection) url.openConnection();
        c.setConnectTimeout(4500);
        c.setReadTimeout(12000);
        c.setRequestMethod(method);
        c.setRequestProperty("Accept", "application/json");
        if (withAuth) c.setRequestProperty("Authorization", "Bearer " + token);
        if (body != null) {
            byte[] data = body.toString().getBytes(StandardCharsets.UTF_8);
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            c.setFixedLengthStreamingMode(data.length);
            try (OutputStream os = c.getOutputStream()) {
                os.write(data);
            }
        }
        int code = c.getResponseCode();
        InputStream stream = code >= 400 ? c.getErrorStream() : c.getInputStream();
        String text = readText(stream);
        JSONObject json = null;
        if (text != null && text.trim().startsWith("{")) {
            try { json = new JSONObject(text); } catch (JSONException ignored) { }
        }
        c.disconnect();
        return new ApiResult(code, text == null ? "" : text, json);
    }

    private String readText(InputStream in) throws IOException {
        if (in == null) return "";
        try (BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = br.readLine()) != null) sb.append(line).append('\n');
            return sb.toString();
        }
    }

    private Bitmap requestImage(String path) throws IOException {
        String full = (path.startsWith("http://") || path.startsWith("https://")) ? path : baseUrl + path;
        URL url = new URL(full);
        HttpURLConnection c = (HttpURLConnection) url.openConnection();
        c.setConnectTimeout(3500);
        c.setReadTimeout(8000);
        c.setRequestProperty("Authorization", "Bearer " + token);
        int code = c.getResponseCode();
        if (code != 200) {
            c.disconnect();
            if (code == 401) throw new AuthExpiredException();
            return null;
        }
        try (InputStream in = c.getInputStream()) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            byte[] bytes = out.toByteArray();
            return BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
        } finally {
            c.disconnect();
        }
    }

    private static final class AuthExpiredException extends IOException {
        AuthExpiredException() { super("unauthorized"); }
    }

    private String errorMessage(ApiResult r) {
        if (r.json != null) {
            String e = r.json.optString("error", "");
            if (!e.isEmpty()) return e;
        }
        if (r.code == 401) return "账号、密码或邀请码不正确，或登录已失效";
        if (r.code == 403) return "当前账号没有这个操作权限";
        if (r.code == 429) return "尝试次数过多，请 60 秒后再试";
        if (r.code == 409) return "主机尚未完成首次管理员设置";
        return "主机返回 HTTP " + r.code;
    }

    // ----------------------------------------------------------------- login
    private void doLogin() {
        if (!buildBaseUrlFromFields()) {
            loginMessage.setText("请输入有效的主机地址和端口");
            return;
        }
        String host = hostEdit.getText().toString().trim();
        String port = portEdit.getText().toString().trim();
        String name = nameEdit.getText().toString().trim();
        String password = passwordEdit.getText().toString();
        String invite = inviteEdit.getText().toString().trim();
        if (invite.isEmpty() && name.isEmpty()) {
            loginMessage.setText("请输入教师姓名；使用邀请码时可只填邀请码");
            return;
        }
        if (invite.isEmpty() && password.isEmpty()) {
            loginMessage.setText("请输入管理员密码，或填写邀请码");
            return;
        }
        loginBtn.setEnabled(false);
        loginBtn.setText("连接中…");
        loginMessage.setText("");
        prefs.edit().putString("host", host).putString("port", port).putString("name", name).apply();
        final String base = baseUrl;
        scheduler.execute(() -> {
            try {
                JSONObject payload = new JSONObject();
                String endpoint;
                if (!invite.isEmpty()) {
                    endpoint = "/api/v1/auth/invite";
                    payload.put("code", invite);
                    payload.put("name", name.isEmpty() ? "Android教师" : name);
                } else {
                    endpoint = "/api/v1/auth/login";
                    payload.put("name", name);
                    payload.put("password", password);
                }
                payload.put("auto_login", true);
                ApiResult r = requestJson("POST", endpoint, payload, false);
                if (r.code != 200 || r.json == null || !r.json.has("token")) {
                    String message = errorMessage(r);
                    ui.post(() -> {
                        loginBtn.setEnabled(true);
                        loginBtn.setText("连接并登录");
                        loginMessage.setText(message);
                    });
                    return;
                }
                ui.post(() -> completeLogin(r.json, base, name));
            } catch (Exception e) {
                Log.e(TAG, "login failed", e);
                ui.post(() -> {
                    loginBtn.setEnabled(true);
                    loginBtn.setText("连接并登录");
                    loginMessage.setText("无法连接主机：请确认同一局域网、IP/端口正确、Windows 防火墙已放行。");
                });
            }
        });
    }

    private void completeLogin(JSONObject json, String base, String fallbackName) {
        final String newToken = json.optString("token", "");
        JSONObject user = json.optJSONObject("user");
        final String newName = user != null ? user.optString("name", fallbackName) : fallbackName;
        final String newRole = user != null ? user.optString("role", "") : "";
        final boolean firstNotice = json.optBoolean("first_login_notice", false);
        ui.post(() -> {
            token = newToken;
            userName = newName;
            userRole = newRole;
            loggedIn = true;
            baseUrl = base;
            passwordEdit.setText("");
            inviteEdit.setText("");
            prefs.edit().putString("token", token)
                    .putString("name", userName)
                    .putString("role", userRole).apply();
            loginBtn.setEnabled(true);
            loginBtn.setText("连接并登录");
            scanBtn.setEnabled(true);
            scanBtn.setText("扫码配对");
            manualPairBtn.setEnabled(true);
            loginMessage.setText("");
            showDashboard();
            startPolling();
            refreshStateNow();
            refreshImageNow();
            if (firstNotice) {
                new AlertDialog.Builder(MainActivity.this)
                        .setTitle("安全提醒")
                        .setMessage("这是课堂观察教师端。只应在校园可信内网使用；不要将主机端口暴露到公网。\n\n" +
                                "扫码/登录获得的教师 token 与当前手机 IP 绑定，更换网络后需重新配对或登录。事件仅作为教师复核线索。")
                        .setPositiveButton("我知道了", (d, w) -> ackNotice())
                        .setCancelable(false)
                        .show();
            }
            Toast.makeText(MainActivity.this, "已连接 " + userName, Toast.LENGTH_SHORT).show();
        });
    }

    private void startQrScan() {
        if (scanBtn != null) scanBtn.setEnabled(true);
        startActivityForResult(new Intent(this, QrScanActivity.class), REQ_QR_SCAN);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_QR_SCAN && resultCode == RESULT_OK && data != null) {
            handlePairQr(data.getStringExtra(QrScanActivity.EXTRA_QR));
        }
    }

    private void handlePairQr(String raw) {
        if (raw == null || raw.trim().isEmpty()) {
            loginMessage.setText("没有扫描到二维码，请重试");
            return;
        }
        try {
            Uri uri = Uri.parse(raw.trim());
            if (!"classroom-observer".equalsIgnoreCase(uri.getScheme())
                    || !"pair".equalsIgnoreCase(uri.getHost())) {
                loginMessage.setText("这不是课堂观察教师端的配对二维码");
                return;
            }
            String host = uri.getQueryParameter("host");
            String port = uri.getQueryParameter("port");
            String code = uri.getQueryParameter("code");
            if (host == null || host.trim().isEmpty() || port == null || port.trim().isEmpty()
                    || code == null || code.trim().isEmpty()) {
                loginMessage.setText("配对二维码内容不完整，请在电脑端重新生成");
                return;
            }
            hostEdit.setText(host.trim());
            portEdit.setText(port.trim());
            if (!buildBaseUrlFromFields()) {
                loginMessage.setText("配对二维码中的主机地址或端口无效");
                return;
            }
            String name = nameEdit.getText().toString().trim();
            pairWithCode(code.trim(), name.isEmpty() ? "Android教师" : name);
        } catch (Exception e) {
            loginMessage.setText("配对二维码无法解析：" + e.getMessage());
        }
    }

    private void pairWithCode(String code, String name) {
        if (!buildBaseUrlFromFields()) {
            loginMessage.setText("请输入有效的主机地址和端口，或重新扫码");
            return;
        }
        final String base = baseUrl;
        loginBtn.setEnabled(false);
        scanBtn.setEnabled(false);
        manualPairBtn.setEnabled(false);
        loginMessage.setText("正在配对…");
        JSONObject payload = new JSONObject();
        try {
            payload.put("code", code);
            payload.put("name", name);
            payload.put("auto_login", true);
        } catch (JSONException ignored) {
        }
        scheduler.execute(() -> {
            try {
                ApiResult r = requestJson("POST", "/api/v1/auth/pair", payload, false);
                if (r.code != 200 || r.json == null || !r.json.has("token")) {
                    final String message = errorMessage(r);
                    ui.post(() -> {
                        loginBtn.setEnabled(true);
                        scanBtn.setEnabled(true);
                        manualPairBtn.setEnabled(true);
                        loginMessage.setText(message);
                    });
                    return;
                }
                completeLogin(r.json, base, name);
            } catch (Exception e) {
                Log.e(TAG, "pair login failed", e);
                ui.post(() -> {
                    loginBtn.setEnabled(true);
                    scanBtn.setEnabled(true);
                    manualPairBtn.setEnabled(true);
                    loginMessage.setText("配对失败：请确认手机与电脑在同一局域网、宿主已放行防火墙，并在电脑上重新生成二维码。");
                });
            }
        });
    }

    private void showManualPairDialog() {
        final EditText codeEdit = new EditText(this);
        codeEdit.setHint("ABCD-EFGH");
        // Visible-password input disables IME suggestions/auto-spacing, which
        // otherwise corrupts short one-time codes on some keyboards.
        codeEdit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
        codeEdit.setFilters(new InputFilter[]{new InputFilter.AllCaps()});
        codeEdit.setTypeface(Typeface.MONOSPACE);
        codeEdit.setSingleLine(true);
        codeEdit.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        codeEdit.setPadding(dp(18), dp(14), dp(18), dp(14));
        StringBuilder msg = new StringBuilder();
        msg.append("在电脑端「设置 → 手机扫码配对」生成二维码，二维码下方显示 8 位配对码；配对码一次有效，默认 5 分钟过期。\n\n");
        msg.append("当前主机：").append(hostEdit.getText().toString().trim()).append(":")
                .append(portEdit.getText().toString().trim()).append("\n");
        msg.append("如果主机/端口不对，请先在登录页修改，或直接扫码自动填入。");
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("输入配对码")
                .setMessage(msg.toString())
                .setView(codeEdit)
                .setPositiveButton("配对", null)
                .setNegativeButton("取消", null)
                .create();
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String code = codeEdit.getText().toString().trim();
            if (code.isEmpty()) {
                Toast.makeText(MainActivity.this, "请输入配对码", Toast.LENGTH_SHORT).show();
                return;
            }
            dialog.dismiss();
            String name = nameEdit.getText().toString().trim();
            pairWithCode(code, name.isEmpty() ? "Android教师" : name);
        }));
        dialog.show();
    }

    private void ackNotice() {
        scheduler.execute(() -> {
            try { requestJson("POST", "/api/v1/auth/ack-notice", new JSONObject(), true); }
            catch (Exception e) { Log.w(TAG, "ack notice failed", e); }
        });
    }

    // ------------------------------------------------------------- polling
    private void startPolling() {
        stopPolling();
        if (!loggedIn) return;
        stateFuture = scheduler.scheduleWithFixedDelay(this::refreshStateNow, 250, 2000, TimeUnit.MILLISECONDS);
        imageFuture = scheduler.scheduleWithFixedDelay(this::refreshImageNow, 250, 1000, TimeUnit.MILLISECONDS);
    }

    private void stopPolling() {
        if (stateFuture != null) { stateFuture.cancel(false); stateFuture = null; }
        if (imageFuture != null) { imageFuture.cancel(false); imageFuture = null; }
    }

    private void refreshStateNow() {
        if (!loggedIn || !stateBusy.compareAndSet(false, true)) return;
        scheduler.execute(() -> {
            try {
                ApiResult r = requestJson("GET", "/api/v1/state", null, true);
                if (r.code == 401) {
                    ui.post(() -> handleAuthExpired());
                    return;
                }
                if (r.code != 200 || r.json == null) throw new IOException(errorMessage(r));
                final JSONObject state = r.json;
                ui.post(() -> applyState(state));
            } catch (Exception e) {
                Log.w(TAG, "state refresh failed", e);
                ui.post(() -> {
                    if (loggedIn) statusView.setText("连接暂时中断：" + e.getMessage());
                });
            } finally {
                stateBusy.set(false);
            }
        });
    }

    private void refreshImageNow() {
        if (!loggedIn || !imageBusy.compareAndSet(false, true)) return;
        scheduler.execute(() -> {
            try {
                boolean clean = cleanCheck != null && cleanCheck.isChecked();
                Bitmap bmp = requestImage("/api/v1/live.jpg" + (clean ? "?clean=1" : ""));
                if (bmp != null) ui.post(() -> liveImage.setImageBitmap(bmp));
            } catch (AuthExpiredException e) {
                ui.post(() -> handleAuthExpired());
            } catch (Exception e) {
                Log.w(TAG, "image refresh failed", e);
            } finally {
                imageBusy.set(false);
            }
        });
    }

    private void handleAuthExpired() {
        if (!loggedIn) return;
        token = "";
        prefs.edit().remove("token").apply();
        showLogin("登录已失效（或 IP 已变化），请重新登录。");
    }

    private void applyState(JSONObject st) {
        try {
            boolean running = st.optBoolean("running", false);
            boolean alerts = st.optBoolean("alerts_enabled", true);
            lastRunning = running;
            lastAlerts = alerts;
            String source = "";
            JSONObject src = st.optJSONObject("source");
            if (src != null) source = src.optString("label", "");
            String audio = "";
            JSONObject a = st.optJSONObject("audio");
            if (a != null) audio = a.optString("mode", "") + (a.optBoolean("speech", false) ? "（检测到语音）" : "");
            int seats = st.optInt("seats_count", 0);
            int pending = st.optInt("pending_count", 0);
            double elapsed = 0.0;
            JSONObject session = st.optJSONObject("session");
            if (session != null) elapsed = session.optDouble("elapsed_seconds", 0.0);
            String ended = st.optString("ended_reason", "");
            String err = st.optString("last_error", "");
            String text = (running ? "● 观察中" : (ended.isEmpty() ? "○ 未开始" : "■ 已结束"))
                    + "  ·  " + source
                    + "  ·  座位 " + seats + "  ·  待确认 " + pending
                    + "  ·  用时 " + String.format(Locale.US, "%.0f", elapsed) + "s"
                    + "  ·  音频 " + (audio.isEmpty() ? "未知" : audio);
            if (!ended.isEmpty() && !running) text += "  ·  " + ended;
            if (!err.isEmpty()) text += "\n错误：" + err;
            statusView.setText(text);
            statusView.setTextColor(err.isEmpty() ? (running ? C_SUCCESS : (ended.isEmpty() ? C_WARNING : C_MUTED)) : C_DANGER);
            startBtn.setEnabled(!running);
            startBtn.setAlpha(running ? 0.45f : 1f);
            stopBtn.setEnabled(running);
            stopBtn.setAlpha(running ? 1f : 0.45f);
            alertsBtn.setText(alerts ? "暂停提醒" : "恢复提醒");
            connectionView.setText("● 已连接  " + baseUrl + "  ·  " + userName + " (" + userRole + ")");

            JSONArray events = st.optJSONArray("events");
            renderEvents(events);
        } catch (Exception e) {
            Log.w(TAG, "apply state failed", e);
        }
    }

    private String statusText(String status) {
        switch (status) {
            case "confirmed": return "已确认";
            case "false_positive": return "误报";
            case "ignored": return "已忽略";
            default: return "待确认";
        }
    }

    private String joinLabels(JSONArray arr) {
        if (arr == null) return "";
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < arr.length(); i++) {
            if (i > 0) sb.append("、");
            sb.append(arr.optString(i));
        }
        return sb.toString();
    }

    private int statusColor(String status) {
        switch (status) {
            case "confirmed": return C_SUCCESS;
            case "false_positive": return C_WARNING;
            case "ignored": return C_MUTED;
            default: return C_WARNING;
        }
    }

    private int statusSoftColor(String status) {
        switch (status) {
            case "confirmed": return Color.rgb(230, 247, 240);
            case "false_positive": return Color.rgb(255, 244, 229);
            case "ignored": return Color.rgb(241, 244, 248);
            default: return Color.rgb(255, 244, 229);
        }
    }

    private void renderEvents(JSONArray events) {
        eventsContainer.removeAllViews();
        int total = events == null ? 0 : events.length();
        eventsHeader.setText("事件（" + total + "）");
        if (total == 0) {
            LinearLayout emptyCard = card();
            TextView empty = label("暂无事件", 15);
            empty.setTypeface(Typeface.DEFAULT_BOLD);
            emptyCard.addView(empty);
            TextView hint = label("开始观察后，待确认的提醒会出现在这里。", 13);
            hint.setTextColor(C_MUTED);
            hint.setPadding(0, dp(4), 0, 0);
            emptyCard.addView(hint);
            eventsContainer.addView(emptyCard, new LinearLayout.LayoutParams(-1, -2));
            return;
        }
        int shown = 0;
        for (int i = 0; i < total && shown < 30; i++) {
            JSONObject ev = events.optJSONObject(i);
            if (ev == null) continue;
            shown++;
            String id = ev.optString("id", "");
            String title = ev.optString("title", "提醒");
            String labels = joinLabels(ev.optJSONArray("seat_labels"));
            String status = ev.optString("status", "pending");
            String snapshotRaw = ev.optString("snapshot_url", "");
            final String snapshotUrl = snapshotRaw.equals("null") ? "" : snapshotRaw;
            double conf = ev.optDouble("confidence", 0.0);
            double duration = ev.optDouble("duration", 0.0);

            LinearLayout card = new LinearLayout(this);
            card.setOrientation(LinearLayout.HORIZONTAL);
            card.setBackground(background(Color.WHITE, 16, C_BORDER, 1));
            card.setElevation(dp(1));
            card.setPadding(dp(12), dp(12), dp(12), dp(10));
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
            clp.setMargins(0, 0, 0, dp(10));
            card.setLayoutParams(clp);

            View stripe = new View(this);
            stripe.setBackgroundColor(statusColor(status));
            LinearLayout.LayoutParams stripeLp = new LinearLayout.LayoutParams(dp(4), ViewGroup.LayoutParams.MATCH_PARENT);
            stripeLp.setMargins(0, dp(2), dp(10), dp(2));
            card.addView(stripe, stripeLp);

            LinearLayout body = new LinearLayout(this);
            body.setOrientation(LinearLayout.VERTICAL);
            card.addView(body, new LinearLayout.LayoutParams(0, -2, 1f));

            LinearLayout headRow = new LinearLayout(this);
            headRow.setOrientation(LinearLayout.HORIZONTAL);
            headRow.setGravity(Gravity.CENTER_VERTICAL);
            TextView head = label(title, 15);
            head.setTypeface(Typeface.DEFAULT_BOLD);
            headRow.addView(head, new LinearLayout.LayoutParams(0, -2, 1f));
            TextView badge = label(statusText(status), 11);
            badge.setTextColor(statusColor(status));
            badge.setBackground(background(statusSoftColor(status), 20, 0, 0));
            badge.setPadding(dp(9), dp(3), dp(9), dp(3));
            headRow.addView(badge);
            body.addView(headRow, new LinearLayout.LayoutParams(-1, -2));

            if (!labels.isEmpty()) {
                TextView seatLine = label(labels, 13);
                seatLine.setTextColor(C_PRIMARY);
                seatLine.setPadding(0, dp(4), 0, 0);
                body.addView(seatLine);
            }
            TextView meta = label(String.format(Locale.US, "%.1fs  ·  置信度 %.2f", duration, conf), 12);
            meta.setTextColor(C_MUTED);
            meta.setPadding(0, dp(3), 0, dp(4));
            body.addView(meta);

            if (status.equals("pending")) {
                Button confirm = styleButton("确认", C_PRIMARY, Color.WHITE, C_PRIMARY, 0,
                        () -> reviewEvent(id, "confirm"));
                Button falsePos = styleButton("误报", Color.WHITE, C_WARNING, Color.rgb(243, 210, 160), 1,
                        () -> reviewEvent(id, "false_positive"));
                Button ignore = ghostButton("忽略", () -> reviewEvent(id, "ignore"));
                body.addView(row(confirm, falsePos, ignore));
            } else if (!snapshotUrl.isEmpty()) {
                Button shot = softButton("查看确认快照", () -> showSnapshot(snapshotUrl));
                body.addView(shot, new LinearLayout.LayoutParams(-1, dp(44)));
            }
            eventsContainer.addView(card);
        }
        if (total > shown) {
            TextView more = label("仅显示最近 " + shown + " 条事件；完整记录请到教师后台查看。", 12);
            more.setTextColor(C_MUTED);
            more.setPadding(dp(2), dp(4), dp(2), dp(6));
            eventsContainer.addView(more, new LinearLayout.LayoutParams(-1, -2));
        }
    }

    private void showSnapshot(String url) {
        if (!loggedIn) return;
        scheduler.execute(() -> {
            try {
                Bitmap bmp = requestImage(url);
                if (bmp == null) {
                    ui.post(() -> Toast.makeText(MainActivity.this, "快照暂不可用（可能未启用快照或还未保存）", Toast.LENGTH_LONG).show());
                    return;
                }
                ui.post(() -> {
                    ImageView iv = new ImageView(MainActivity.this);
                    iv.setAdjustViewBounds(true);
                    iv.setScaleType(ImageView.ScaleType.FIT_CENTER);
                    iv.setBackgroundColor(Color.rgb(14, 20, 32));
                    iv.setImageBitmap(bmp);
                    new AlertDialog.Builder(MainActivity.this)
                            .setTitle("事件确认快照")
                            .setView(iv)
                            .setPositiveButton("关闭", null)
                            .show();
                });
            } catch (AuthExpiredException e) {
                ui.post(this::handleAuthExpired);
            } catch (Exception e) {
                Log.w(TAG, "snapshot fetch failed", e);
                ui.post(() -> Toast.makeText(MainActivity.this, "快照加载失败", Toast.LENGTH_LONG).show());
            }
        });
    }

    // ----------------------------------------------------------- controls
    private void runPost(String path, JSONObject body, String okMessage) {
        if (!loggedIn) return;
        scheduler.execute(() -> {
            try {
                ApiResult r = requestJson("POST", path, body == null ? new JSONObject() : body, true);
                if (r.code == 401) { ui.post(this::handleAuthExpired); return; }
                if (r.code != 200) {
                    final String msg = errorMessage(r);
                    ui.post(() -> Toast.makeText(MainActivity.this, msg, Toast.LENGTH_LONG).show());
                    return;
                }
                if (okMessage != null) ui.post(() -> Toast.makeText(MainActivity.this, okMessage, Toast.LENGTH_SHORT).show());
                ui.post(this::refreshStateNow);
                ui.post(this::refreshImageNow);
            } catch (Exception e) {
                Log.e(TAG, "POST " + path + " failed", e);
                ui.post(() -> Toast.makeText(MainActivity.this, "请求失败：" + e.getMessage(), Toast.LENGTH_LONG).show());
            }
        });
    }

    private void startSession() { runPost("/api/v1/session/start", new JSONObject(), "已请求开始观察"); }
    private void stopSession() { runPost("/api/v1/session/stop", new JSONObject(), "已请求停止观察"); }

    private void toggleAlerts() {
        JSONObject body = new JSONObject();
        try { body.put("enabled", !lastAlerts); } catch (JSONException ignored) {}
        runPost("/api/v1/alerts", body, !lastAlerts ? "已恢复提醒" : "已暂停提醒");
    }

    private void reviewEvent(String id, String action) {
        JSONObject body = new JSONObject();
        try { body.put("action", action); } catch (JSONException ignored) {}
        runPost("/api/v1/events/" + id + "/review", body,
                action.equals("confirm") ? "已确认" : (action.equals("false_positive") ? "已标记误报" : "已忽略"));
    }

    private void logout() {
        if (!loggedIn) { showLogin(""); return; }
        stopPolling();
        scheduler.execute(() -> {
            try { requestJson("POST", "/api/v1/auth/logout", new JSONObject(), true); }
            catch (Exception ignored) { }
            ui.post(() -> {
                token = "";
                userName = "";
                userRole = "";
                prefs.edit().remove("token").apply();
                passwordEdit.setText("");
                liveImage.setImageDrawable(null);
                eventsContainer.removeAllViews();
                showLogin("已退出登录。");
            });
        });
    }
}
