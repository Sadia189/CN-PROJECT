#ifndef __TTLPENDINGQUEUE_H
#define __TTLPENDINGQUEUE_H

#include "inet/queueing/queue/PacketQueue.h"

class TtlPendingQueue : public inet::queueing::PacketQueue
{
  protected:
    omnetpp::simtime_t packetTtl = -1;
    omnetpp::cMessage *expirationTimer = nullptr;
    long expiredCount = 0;
    long missingTagCount = 0;

    static omnetpp::simsignal_t packetExpiredSignal;

  protected:
    virtual void initialize(int stage) override;
    virtual void handleMessage(omnetpp::cMessage *msg) override;
    virtual void finish() override;
    virtual void refreshDisplay() const override {}

    bool extractCreationTime(const inet::Packet *packet, omnetpp::simtime_t& creationTime) const;
    void purgeExpiredPackets();
    void rescheduleExpirationTimer();

  public:
    virtual ~TtlPendingQueue();

    virtual void pushPacket(inet::Packet *packet, const omnetpp::cGate *gate) override;
    virtual inet::Packet *pullPacket(const omnetpp::cGate *gate) override;
};

#endif
