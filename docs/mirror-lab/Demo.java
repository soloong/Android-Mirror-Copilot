package io.github.soloong.mirrorstory;

import android.app.Activity;
import android.content.res.Configuration;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.*;
import android.widget.*;

/** Three deterministic screens for gesture, transition and transient text checks. */
public class Demo extends Activity {
    private float startX, startY;
    private boolean passed;
    private int page, generation;
    private LinearLayout screen;
    private TextView status, heading, caption, badge;
    private Button run, next;
    private int ink, accent;

    private int dp(int n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }

    private TextView label(int size, int color) {
        TextView view = new TextView(this);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setGravity(Gravity.CENTER);
        view.setTypeface(Typeface.DEFAULT_BOLD);
        screen.addView(view);
        return view;
    }

    private Button button(int color, int foreground) {
        Button button = new Button(this);
        button.setAllCaps(false);
        button.setTextSize(16);
        button.setTextColor(foreground);
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(15));
        button.setBackground(shape);
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(dp(250),dp(52));
        layout.topMargin=dp(10);
        screen.addView(button,layout);
        return button;
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        boolean dark = (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        ink = dark ? 0xfff4f8ff : 0xff142854;
        accent = dark ? 0xff84dfce : 0xff136b66;
        screen = new LinearLayout(this);
        screen.setOrientation(LinearLayout.VERTICAL);
        screen.setGravity(Gravity.CENTER);
        screen.setBackgroundColor(dark ? 0xff101c32 : 0xfff1f6fc);
        badge = label(12,accent);
        badge.setLetterSpacing(.16f);
        heading = label(30,ink);
        heading.setPadding(0,dp(12),0,dp(4));
        caption = label(13,accent);
        status = label(22,ink);
        status.setPadding(0,dp(14),0,dp(6));
        run = button(0xff2456ce,0xffffffff);
        next = button(dark ? 0xff203559 : 0xffdde8fc,ink);
        run.setOnClickListener(v -> activate());
        next.setOnClickListener(v -> show((page+1)%3));
        screen.setOnTouchListener((view,event) -> {
            if (event.getAction()==MotionEvent.ACTION_DOWN) {
                startX=event.getX();
                startY=event.getY();
            }
            if (event.getAction()==MotionEvent.ACTION_UP) {
                float dx=event.getX()-startX, dy=event.getY()-startY;
                if (Math.abs(dx)>Math.abs(dy) && Math.abs(dx)>100) show((page+(dx<0?1:2))%3);
                else if (dy < -100) status.setText("Swiped up");
            }
            return true;
        });
        setContentView(screen);
        show(0);
    }

    private void show(int index) {
        page=index;
        passed=false;
        int token=++generation;
        badge.setText("MIRROR LAB     /     0"+(page+1)+"   OF   03");
        heading.setText(new String[]{"Mirror Lab","Motion studio","Signal board"}[page]);
        caption.setText(new String[]{"Gesture check","Watch each letter appear","Catch the short message"}[page]);
        status.setText(new String[]{"Ready","","Waiting"}[page]);
        run.setText(new String[]{"Run test","Replay animation","Show signal"}[page]);
        next.setText(page==2?"Start over":"Next page");
        screen.setTranslationX(dp(45));
        screen.setAlpha(.2f);
        screen.animate().alpha(1).translationX(0).setDuration(320).start();
        if (page==1) type(token,0);
    }

    private void type(int token,int length) {
        if (token!=generation) return;
        String text="Hello, Copilot!";
        status.setText(text.substring(0,length));
        if (length<text.length()) status.postDelayed(() -> type(token,length+1),80);
    }

    private void activate() {
        if (page==1) { show(1); return; }
        if (page==2) {
            int token=++generation;
            status.setText("Signal received");
            status.postDelayed(() -> {
                if (generation==token) status.setText("Delivered");
            },1200);
            return;
        }
        passed = !passed;
        status.setText(passed ? "Passed" : "Ready");
        status.setScaleX(.8f);
        status.setScaleY(.8f);
        status.animate().scaleX(1).scaleY(1).setDuration(240).start();
    }
}
