package smoke;

import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class WorkerTest {
    // Passes unless the worker thread is delayed by more than 500 ms.
    @Test
    public void finishesInTime() throws Exception {
        Worker w = new Worker();
        w.start();
        Thread.sleep(500);
        assertTrue("worker did not finish", w.isDone());
    }
}
