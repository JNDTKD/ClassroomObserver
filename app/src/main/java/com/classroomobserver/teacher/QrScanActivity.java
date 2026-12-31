package com.classroomobserver.teacher;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.ImageFormat;
import android.graphics.drawable.GradientDrawable;
import android.hardware.Camera;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.google.zxing.BarcodeFormat;
import com.google.zxing.BinaryBitmap;
import com.google.zxing.DecodeHintType;
import com.google.zxing.MultiFormatReader;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.Result;
import com.google.zxing.common.HybridBinarizer;

import java.util.Collections;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Minimal camera QR scanner built on the platform camera + ZXing core.
 * No Play Services / ML Kit / CameraX dependency, so the APK stays small and
 * works on an offline classroom LAN.
 */
public class QrScanActivity extends Activity implements SurfaceHolder.Callback, Camera.PreviewCallback {
    public static final String EXTRA_QR = "qr";
    private static final int REQ_CAMERA = 901;
    private static final long DECODE_INTERVAL_MS = 420;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService decoder = Executors.newSingleThreadExecutor();
    private final AtomicBoolean decoding = new AtomicBoolean(false);
    private final Map<DecodeHintType, Object> hints = new EnumMap<>(DecodeHintType.class);

    private SurfaceView preview;
    private Camera camera;
    private int previewWidth;
    private int previewHeight;
    private boolean surfaceReady;
    private boolean cameraPermissionAsked;
    private long lastDecodeAt;
    private boolean finished;
    private TextView hintView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(Color.BLACK);
        getWindow().setNavigationBarColor(Color.BLACK);
        hints.put(DecodeHintType.TRY_HARDER, Boolean.TRUE);
        hints.put(DecodeHintType.POSSIBLE_FORMATS, Collections.singletonList(BarcodeFormat.QR_CODE));
        setContentView(buildLayout());
        if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            // Camera starts in surfaceCreated when the preview is ready.
        } else {
            cameraPermissionAsked = true;
            requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
        }
    }

    private int dp(int value) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value, getResources().getDisplayMetrics());
    }

    private View buildLayout() {
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);

        preview = new SurfaceView(this);
        preview.getHolder().addCallback(this);
        root.addView(preview, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        View frame = new View(this);
        GradientDrawable border = new GradientDrawable();
        border.setColor(Color.TRANSPARENT);
        border.setStroke(dp(3), Color.WHITE);
        border.setCornerRadius(dp(22));
        frame.setBackground(border);
        int side = Math.min(dp(280), getResources().getDisplayMetrics().widthPixels - dp(56));
        FrameLayout.LayoutParams flp = new FrameLayout.LayoutParams(side, side, Gravity.CENTER);
        flp.topMargin = dp(20);
        root.addView(frame, flp);

        TextView title = new TextView(this);
        title.setText("扫码配对");
        title.setTextColor(Color.WHITE);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
        title.setGravity(Gravity.CENTER);
        title.setPadding(dp(24), dp(22), dp(24), dp(8));
        title.setBackgroundColor(Color.argb(110, 0, 0, 0));
        FrameLayout.LayoutParams tlp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP);
        root.addView(title, tlp);

        TextView cancel = new TextView(this);
        cancel.setText("取消");
        cancel.setTextColor(Color.WHITE);
        cancel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        cancel.setPadding(dp(20), dp(20), dp(24), dp(20));
        cancel.setOnClickListener(v -> finish());
        FrameLayout.LayoutParams clp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.END);
        root.addView(cancel, clp);

        hintView = new TextView(this);
        hintView.setText("将电脑端「设置 → 手机扫码配对」的二维码放入框内\n二维码 5 分钟内有效，且只能使用一次");
        hintView.setTextColor(Color.WHITE);
        hintView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        hintView.setGravity(Gravity.CENTER);
        hintView.setLineSpacing(dp(3), 1f);
        hintView.setPadding(dp(22), dp(18), dp(22), dp(32));
        hintView.setBackgroundColor(Color.argb(120, 0, 0, 0));
        FrameLayout.LayoutParams hlp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
        root.addView(hintView, hlp);
        return root;
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode != REQ_CAMERA) return;
        if (grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
            if (surfaceReady) openCamera();
        } else {
            Toast.makeText(this, "需要摄像头权限才能扫描二维码；也可返回手动输入配对码", Toast.LENGTH_LONG).show();
            finish();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (surfaceReady && checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            openCamera();
        }
    }

    @Override
    protected void onPause() {
        stopCamera();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        stopCamera();
        decoder.shutdownNow();
        super.onDestroy();
    }

    private void openCamera() {
        if (camera != null || finished) return;
        try {
            camera = Camera.open(0);
            if (camera == null) throw new IllegalStateException("没有可用摄像头");
            Camera.Parameters params = camera.getParameters();
            params.setPreviewFormat(ImageFormat.NV21);
            Camera.Size chosen = choosePreviewSize(params.getSupportedPreviewSizes());
            if (chosen != null) {
                params.setPreviewSize(chosen.width, chosen.height);
                previewWidth = chosen.width;
                previewHeight = chosen.height;
            } else {
                Camera.Size current = params.getPreviewSize();
                previewWidth = current.width;
                previewHeight = current.height;
            }
            List<String> focusModes = params.getSupportedFocusModes();
            if (focusModes != null && focusModes.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO)) {
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO);
            } else if (focusModes != null && focusModes.contains(Camera.Parameters.FOCUS_MODE_AUTO)) {
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_AUTO);
            }
            camera.setParameters(params);
            camera.setDisplayOrientation(displayOrientation());
            camera.setPreviewDisplay(preview.getHolder());
            camera.setPreviewCallback(this);
            camera.startPreview();
            if (hintView != null) {
                hintView.setText("将电脑端「设置 → 手机扫码配对」的二维码放入框内\n二维码 5 分钟内有效，且只能使用一次");
            }
        } catch (Exception e) {
            stopCamera();
            Toast.makeText(this, "无法打开摄像头：" + e.getMessage() + "；可返回手动输入配对码", Toast.LENGTH_LONG).show();
            finish();
        }
    }

    private Camera.Size choosePreviewSize(List<Camera.Size> sizes) {
        if (sizes == null || sizes.isEmpty()) return null;
        Camera.Size best = sizes.get(0);
        long bestScore = Long.MAX_VALUE;
        for (Camera.Size s : sizes) {
            long longSide = Math.max(s.width, s.height);
            long shortSide = Math.min(s.width, s.height);
            // Prefer a smooth 16:9 preview around 720p, but never choose a huge sensor mode.
            long score = Math.abs(longSide - 1280) + Math.abs(shortSide - 720);
            if (longSide > 1920) score += 2000;
            if (score < bestScore) {
                bestScore = score;
                best = s;
            }
        }
        return best;
    }

    private int displayOrientation() {
        int rotation = getWindowManager().getDefaultDisplay().getRotation();
        int degrees = 0;
        switch (rotation) {
            case 1: degrees = 90; break;
            case 2: degrees = 180; break;
            case 3: degrees = 270; break;
            default: degrees = 0;
        }
        Camera.CameraInfo info = new Camera.CameraInfo();
        Camera.getCameraInfo(0, info);
        return (info.orientation - degrees + 360) % 360;
    }

    private void stopCamera() {
        if (camera == null) return;
        try {
            camera.setPreviewCallback(null);
            camera.stopPreview();
            camera.release();
        } catch (Exception ignored) {
        } finally {
            camera = null;
        }
    }

    @Override
    public void surfaceCreated(SurfaceHolder holder) {
        surfaceReady = true;
        if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            openCamera();
        }
    }

    @Override
    public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {
        if (camera != null && checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            try {
                camera.stopPreview();
                camera.setPreviewDisplay(holder);
                camera.startPreview();
            } catch (Exception ignored) {
            }
        }
    }

    @Override
    public void surfaceDestroyed(SurfaceHolder holder) {
        surfaceReady = false;
        stopCamera();
    }

    @Override
    public void onPreviewFrame(byte[] data, Camera camera) {
        if (data == null || finished || camera != this.camera) return;
        long now = SystemClock.elapsedRealtime();
        if (now - lastDecodeAt < DECODE_INTERVAL_MS) return;
        if (!decoding.compareAndSet(false, true)) return;
        lastDecodeAt = now;
        final int w = previewWidth;
        final int h = previewHeight;
        if (w <= 0 || h <= 0 || data.length < w * h) {
            decoding.set(false);
            return;
        }
        final byte[] luma = new byte[w * h];
        System.arraycopy(data, 0, luma, 0, luma.length);
        decoder.execute(() -> {
            try {
                decodeLuma(luma, w, h);
            } catch (Exception ignored) {
                // Keep scanning; transient camera frames are expected.
            } finally {
                decoding.set(false);
            }
        });
    }

    private void decodeLuma(byte[] luma, int width, int height) {
        MultiFormatReader reader = new MultiFormatReader();
        reader.setHints(hints);
        try {
            for (int i = 0; i < 4; i++) {
                int degrees = i * 90;
                byte[] rotated = rotateLuma(luma, width, height, degrees);
                int rw = (degrees == 90 || degrees == 270) ? height : width;
                int rh = (degrees == 90 || degrees == 270) ? width : height;
                PlanarYUVLuminanceSource source = new PlanarYUVLuminanceSource(rotated, rw, rh, 0, 0, rw, rh, false);
                BinaryBitmap bitmap = new BinaryBitmap(new HybridBinarizer(source));
                try {
                    Result result = reader.decodeWithState(bitmap);
                    if (result != null && result.getText() != null && !result.getText().isEmpty()) {
                        deliver(result.getText());
                        return;
                    }
                } catch (Exception decodeError) {
                    // try the next rotation
                } finally {
                    reader.reset();
                    reader.setHints(hints);
                }
            }
        } finally {
            reader.reset();
        }
    }

    private byte[] rotateLuma(byte[] src, int w, int h, int degrees) {
        if (degrees == 0) return src;
        byte[] out = new byte[w * h];
        if (degrees == 180) {
            for (int i = 0, j = out.length - 1; i < out.length; i++, j--) out[i] = src[j];
            return out;
        }
        if (degrees == 90) {
            // clockwise
            for (int y = 0; y < h; y++) {
                for (int x = 0; x < w; x++) {
                    int nx = h - 1 - y;
                    int ny = x;
                    out[ny * h + nx] = src[y * w + x];
                }
            }
        } else {
            // 270 clockwise (counter-clockwise)
            for (int y = 0; y < h; y++) {
                for (int x = 0; x < w; x++) {
                    int nx = y;
                    int ny = w - 1 - x;
                    out[ny * h + nx] = src[y * w + x];
                }
            }
        }
        return out;
    }

    private void deliver(String text) {
        if (finished) return;
        ui.post(() -> {
            if (finished) return;
            finished = true;
            stopCamera();
            Intent data = new Intent();
            data.putExtra(EXTRA_QR, text);
            setResult(RESULT_OK, data);
            finish();
        });
    }
}
