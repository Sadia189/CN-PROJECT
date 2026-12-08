#include "TtlPendingQueue.h"

#include <vector>
#include "inet/common/TimeTag_m.h"
#include "inet/linklayer/ieee80211/mac/Ieee80211Frame_m.h"

using namespace omnetpp;
using namespace inet;
using namespace inet::ieee80211;

Define_Module(TtlPendingQueue);

simsignal_t TtlPendingQueue::packetExpiredSignal = registerSignal("packetExpired");

TtlPendingQueue::~TtlPendingQueue()
{
    cancelAndDelete(expirationTimer);
}

void TtlPendingQueue::initialize(int stage)
{
    PacketQueue::initialize(stage);
    if (stage == INITSTAGE_LOCAL) {
        packetTtl = par("packetTtl");
        expirationTimer = new cMessage("ttlExpirationTimer");
        expiredCount = 0;
        missingTagCount = 0;
        WATCH(expiredCount);
        WATCH(missingTagCount);
    }
}

bool TtlPendingQueue::extractCreationTime(const Packet *packet, simtime_t& creationTime) const
{
    if (packet == nullptr || packet->getByteLength() <= 0)
        return false;

    // Never expire IEEE 802.11 management frames
    auto macHdr = packet->peekAtFront<Ieee80211MacHeader>(b(-1), Chunk::PF_ALLOW_NULLPTR);
    if (macHdr != nullptr && dynamicPtrCast<const Ieee80211MgmtHeader>(macHdr) != nullptr)
        return false;

    // Read CreationTimeTag preserved inside encapsulated UDP application payload chunk
    auto tags = packet->peekData()->getAllTags<CreationTimeTag>();
    if (tags.empty())
        return false;

    simtime_t earliest = tags[0].getTag()->getCreationTime();
    for (size_t i = 1; i < tags.size(); i++) {
        simtime_t t = tags[i].getTag()->getCreationTime();
        if (t < earliest)
            earliest = t;
    }
    creationTime = earliest;
    return true;
}

void TtlPendingQueue::purgeExpiredPackets()
{
    if (packetTtl <= SIMTIME_ZERO)
        return;

    simtime_t now = simTime();
    std::vector<Packet *> toExpire;

    int n = getNumPackets();
    for (int i = 0; i < n; i++) {
        Packet *pkt = getPacket(i);
        simtime_t ct;
        if (extractCreationTime(pkt, ct) && (now - ct >= packetTtl)) {
            toExpire.push_back(pkt);
        }
    }

    for (Packet *pkt : toExpire) {
        removePacket(pkt);
        emit(packetExpiredSignal, pkt);
        expiredCount++;
        dropPacket(pkt, LIFETIME_EXPIRED);
    }

    rescheduleExpirationTimer();
}

void TtlPendingQueue::rescheduleExpirationTimer()
{
    if (packetTtl <= SIMTIME_ZERO)
        return;

    cancelEvent(expirationTimer);

    bool found = false;
    simtime_t nextExpiry = SIMTIME_ZERO;
    int n = getNumPackets();
    for (int i = 0; i < n; i++) {
        Packet *pkt = getPacket(i);
        simtime_t ct;
        if (extractCreationTime(pkt, ct)) {
            simtime_t expTime = ct + packetTtl;
            if (!found || expTime < nextExpiry) {
                nextExpiry = expTime;
                found = true;
            }
        }
    }

    if (found) {
        simtime_t scheduleTime = (nextExpiry > simTime()) ? nextExpiry : simTime();
        scheduleAt(scheduleTime, expirationTimer);
    }
}

void TtlPendingQueue::handleMessage(cMessage *msg)
{
    if (msg == expirationTimer) {
        purgeExpiredPackets();
    }
    else {
        PacketQueue::handleMessage(msg);
    }
}

void TtlPendingQueue::pushPacket(Packet *packet, const cGate *gate)
{
    Enter_Method_Silent();
    if (packetTtl > SIMTIME_ZERO) {
        purgeExpiredPackets();
        simtime_t ct;
        if (extractCreationTime(packet, ct)) {
            if (simTime() - ct >= packetTtl) {
                emit(packetExpiredSignal, packet);
                expiredCount++;
                dropPacket(packet, LIFETIME_EXPIRED);
                return;
            }
        }
        else {
            auto macHdr = packet->peekAtFront<Ieee80211MacHeader>(b(-1), Chunk::PF_ALLOW_NULLPTR);
            if (macHdr == nullptr || dynamicPtrCast<const Ieee80211MgmtHeader>(macHdr) == nullptr)
                missingTagCount++;
        }
    }

    PacketQueue::pushPacket(packet, gate);

    if (packetTtl > SIMTIME_ZERO) {
        rescheduleExpirationTimer();
    }
}

Packet *TtlPendingQueue::pullPacket(const cGate *gate)
{
    Enter_Method_Silent();
    Packet *pkt = PacketQueue::pullPacket(gate);
    if (packetTtl > SIMTIME_ZERO) {
        rescheduleExpirationTimer();
    }
    return pkt;
}

void TtlPendingQueue::finish()
{
    PacketQueue::finish();
    recordScalar("ttlExpiredCount", expiredCount);
    recordScalar("ttlMissingTagCount", missingTagCount);
}

namespace inet {
namespace internal {
void refreshDisplayString(omnetpp::cModule *module, const inet::StringFormat::IResolver *resolver) {}
} // namespace internal
} // namespace inet
