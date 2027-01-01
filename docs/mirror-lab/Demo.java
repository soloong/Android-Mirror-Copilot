package io.github.soloong.mirrorstory;

import android.app.Activity;
import android.os.Bundle;
import android.view.*;
import android.widget.*;

public class Demo extends Activity {
    private float start;
    private TextView status;
    private boolean passed;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout screen = new LinearLayout(this);
        screen.setOrientation(LinearLayout.VERTICAL);
        screen.setGravity(Gravity.CENTER);
        screen.setBackgroundColor(0xfff6f9fe);
        TextView title = new TextView(this);
        title.setText("Mirror Lab");
        title.setTextSize(36);
        title.setTextColor(0xff142854);
        screen.addView(title);
        status = new TextView(this);
        status.setText("Ready");
        status.setTextSize(28);
        status.setTextColor(0xff1763cf);
        status.setPadding(0,64,0,64);
        screen.addView(status);
        Button run = new Button(this);
        run.setText("Run test");
        run.setAllCaps(false);
        run.setTextSize(21);
        run.setBackgroundColor(0xff1858be);
        run.setTextColor(0xffffffff);
        run.setOnClickListener(view -> {
            passed = !passed;
            status.setText(passed ? "Passed" : "Ready");
        });
        screen.addView(run, 610, 168);
        screen.setOnTouchListener((view,event) -> {
            if (event.getAction() == MotionEvent.ACTION_DOWN) start = event.getY();
            if (event.getAction() == MotionEvent.ACTION_UP && start - event.getY() > 100)
                status.setText("Swiped up");
            return true;
        });
        setContentView(screen);
    }
}
