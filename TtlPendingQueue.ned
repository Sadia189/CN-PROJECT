import inet.linklayer.ieee80211.mac.queue.PendingQueue;

simple TtlPendingQueue extends PendingQueue
{
    parameters:
        @class(TtlPendingQueue);
        double packetTtl @unit(s) = default(-1s); // <= 0s disables TTL (pure FIFO baseline)
        @signal[packetExpired](type=inet::Packet);
        @statistic[packetExpired](title="packets expired due to TTL"; record=count,sum(packetBytes); interpolationmode=none);
}