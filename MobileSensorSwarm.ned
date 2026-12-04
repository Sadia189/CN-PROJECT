
import inet.networklayer.configurator.ipv4.Ipv4NetworkConfigurator;
import inet.physicallayer.wireless.ieee80211.packetlevel.Ieee80211ScalarRadioMedium;
import inet.node.inet.AdhocHost;

network MobileSensorSwarm
{
    parameters:
        int numSensors = default(3);

        @display("bgb=1438,737");
    submodules:
        configurator: Ipv4NetworkConfigurator {
            @display("p=36,35");
        }

        // First wireless segment
        radioMedium1: Ieee80211ScalarRadioMedium {
            @display("p=288,38");
        }

        // Second wireless segment
        radioMedium2: Ieee80211ScalarRadioMedium {
            @display("p=632,34");
        }

        // Sensor nodes
        sensor[numSensors]: AdhocHost {
            @display("p=588,547,row,80");
        }

        // Mobile cluster head with two wireless interfaces
        head: AdhocHost {
            parameters:
                numWlanInterfaces = 2;
                @display("p=184,341;i=device/router");
        }

        // Final destination
        sink: AdhocHost {
            @display("p=1187,307;i=device/server");
        }
}
