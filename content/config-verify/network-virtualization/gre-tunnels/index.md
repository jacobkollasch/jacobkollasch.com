---
title: "GRE Tunnels Config & Verify"
linkTitle: "GRE Tunnels"
date: 2026-12-09
description: "Config page for GRE Tunnels"
---

## High-Level Breakdown
- [RFC 2784](https://www.rfc-editor.org/info/rfc2784/)
- Port - IP/47
- Wireshark Filter `ip.proto == 47`
- Creates and overlay network using underlay network to transport data
	- GRE tunnel is the overlay
	- Physical path traffic takes to reach GRE tunnel source and destinations is the underlay
- GRE tunnels traffic by encapsulating the original packet inside of a GRE packet that uses a new GRE IP header
- New GRE IP header uses tunnel endpoint IP addresses to send traffic across the path without the inner packet needing to be inspected or de-encapsulated until it reaches remote tunnel destination router
- GRE tunnel overlay IP addresses are used for routing
- Most common use of GRE is to create GRE over IPsec VPNs , but can be used anytime traffic needs to be tunneled
- GRE **does not encrypt payload traffic**
- **Recursive Routing** when a router learns a route to GRE tunnel underlay destination IP through the GRE tunnel	
	- Most common issue when configuring GRE
	- Easily happens when using the same routing protocol for underlay and overlay network
	- **Avoid** by configuring static route to underlay tunnel destination, and use routing protocols fro traffic going over gre tunnel. **Note** This is a simple solution that might not always be the best option.
```
%TUN-5-RECURDOWN: Tunnel0 temporarily disabled due to recursive routing
```


## GRE Encapsulation Example
![](pasted-image-20261207051539.png)
- Example of IP headers with GRE when pinging from loopback interface on R1 to loopback interface on R4
	- Note outer headers always use tunnel IPs
![](pasted-image-20261208055635.png)
![](pasted-image-20261208063115.png)
## GRE Tunnel Configuration
### Configure physical underlay 
- Enable interface with an IP address that is reachable from the remote side of the tunnel
### Configuration Steps to build GRE tunnel
1. Create tunnel interface
2. Specify tunnel source - `tunnel soure {interface}`
	- Use physical or loopback interface name. **ip address is rarely used for source**
		- loopback can be used so if physical interface fails another physical interface can take over to avoid tunnel going down
3. Specify tunnel destination - `tunnel destination {ip-address}`
	- Use underlay IP that lives on the other end of the tunnel
4.  Specify tunnel IP address - `ip address {ip-address} {subnet-mask}`
	- Overlay tunnel IP address that lives on this router
5. Specify bandwidth - `bandwidth {kilobits-per-sec}`
	- Virtual interfaces don't know latency, so reference bandwidth helps routing protocols do best path calculation
	- Also used for QoS decisions
6.  Enable keepalive timer - `keepalive {sec} {retries}`
	- Line protocol (L2 connectivity) enters up on tunnel interfaces when route to destination is in the routing table
	- Configuring a keepalive ensure other side can be reached, if not configured, routing protocol dead timers are used to detect loss in connectivity which can take longer
	- Default value is 10 seconds with 3 retries
7.  Specify MTU - `ip mtu {mtu}`
	- GRE adds 24 bytes (gre without ipsec) up to 86 bytes (with aes and sha-256 ipsec), and more depending if ipsec is using tunnel or transport mode, or if `NAT-T` is configured. 
	- When you set MTU in tunnel configuration it tells router to perform the fragmentation in advance of host having to detect and specify
	- Calculate your worst case overhead and subtract it from 1500 (default MTU, make sure to use actual egress MTU if WAN technology is adding overhead)
		- So if using default Ethernet MTU and say your estimated worst case overhead is 89 bytes
		- 1500-89 = 1411 bytes
		- Configure MTU as 1411
	- 1400 is a safe value for most if not all GRE over ipsec deployments
8. Repeat config on other side with the respective source interface and IP
### GRE Tunnel Template Configuration
```
! Underlay interface IP address
interface {name}
 ip address {ip-address} {subnet}
 exit
!
! Tunnel Interface
interface tunnel {number}
  tunnel source {interface}
  tunnel destination {ip-address}
  ip address {tunnel-ip} {subnet-mask}
  !
  bandwidth {kilobits-per-sec}
  keepalive {sec} {retries}
  ip mtu {mtu}
```
## GRE Tunnel Verification
1. Verify connectivity between underlay IPs with `ping` and/or `traceroute`
2. Verify connectivity between overlay IPs (one end of tunnel to the other) with `ping` and/or `traceroute`
3. Verify underlay interface configurations
```
sh run interface (underlay-int)
```
4. Verify tunnel (overlay) interface configurations
```
sh run interface (tunnel)
```
5. Verify interfaces are up/up
```
sh ip int br
```
6. Verify routing
```
sh ip route
```

## Example Configuration
### GRE Tunnel Configuration Example
![](pasted-image-20261208063102.png)
```R1
! R1
interface GigabitEthernet0/1
 ip address 192.0.2.1 255.255.255.252
!
interface Tunnel0
 bandwidth 1000
 ip address 192.168.100.1 255.255.255.0
 ip mtu 1400
 keepalive 10 3
 tunnel source GigabitEthernet0/1
 tunnel destination 198.51.100.2
```
```R4
! R4
interface GigabitEthernet0/1
 ip address 198.51.100.2 255.255.255.252
!
interface Tunnel0
 bandwidth 1000
 ip address 192.168.100.2 255.255.255.0
 ip mtu 1400
 keepalive 10 3
 tunnel source GigabitEthernet0/1
 tunnel destination 192.0.2.1
```
### GRE Tunnel Verification Example 
1. Verify connectivity between underlay IPs with `ping` and/or `traceroute`
```
R1#ping 198.51.100.2 source gi0/1
Type escape sequence to abort.
Sending 5, 100-byte ICMP Echos to 198.51.100.2, timeout is 2 seconds:
Packet sent with a source address of 192.0.2.1
!!!!!
Success rate is 100 percent (5/5), round-trip min/avg/max = 4/4/5 ms

R1#traceroute 198.51.100.2
Type escape sequence to abort.
Tracing the route to 198.51.100.2
VRF info: (vrf in name/id, vrf out name/id)
  1 192.0.2.2 2 msec 3 msec 3 msec
  2 203.0.113.2 3 msec 4 msec 3 msec
  3 198.51.100.2 4 msec 5 msec *
```
2. Verify connectivity between overlay IPs (one end of tunnel to the other) with `ping` and/or `traceroute`
```
R1#ping 192.168.100.2
Type escape sequence to abort.
Sending 5, 100-byte ICMP Echos to 192.168.100.2, timeout is 2 seconds:
!!!!!
Success rate is 100 percent (5/5), round-trip min/avg/max = 4/4/5 ms
R1#trace 192.168.100.2
Type escape sequence to abort.
Tracing the route to 192.168.100.2
VRF info: (vrf in name/id, vrf out name/id)
  1 192.168.100.2 5 msec 5 msec *
```
3. Verify routing
```
R1#sh ip route
Codes: L - local, C - connected, S - static, R - RIP, M - mobile, B - BGP
       D - EIGRP, EX - EIGRP external, O - OSPF, IA - OSPF inter area
       N1 - OSPF NSSA external type 1, N2 - OSPF NSSA external type 2
       E1 - OSPF external type 1, E2 - OSPF external type 2
       i - IS-IS, su - IS-IS summary, L1 - IS-IS level-1, L2 - IS-IS level-2
       ia - IS-IS inter area, * - candidate default, U - per-user static route
       o - ODR, P - periodic downloaded static route, H - NHRP, l - LISP
       a - application route
       + - replicated route, % - next hop override, p - overrides from PfR

Gateway of last resort is 0.0.0.0 to network 0.0.0.0

S*    0.0.0.0/0 is directly connected, Tunnel0
      1.0.0.0/32 is subnetted, 1 subnets
C        1.1.1.1 is directly connected, Loopback0
      192.0.2.0/24 is variably subnetted, 2 subnets, 2 masks
C        192.0.2.0/30 is directly connected, GigabitEthernet0/1
L        192.0.2.1/32 is directly connected, GigabitEthernet0/1
      192.168.100.0/24 is variably subnetted, 2 subnets, 2 masks
C        192.168.100.0/24 is directly connected, Tunnel0
L        192.168.100.1/32 is directly connected, Tunnel0
      198.51.100.0/30 is subnetted, 1 subnets
O        198.51.100.0 [110/3] via 192.0.2.2, 5d18h, GigabitEthernet0/1
      203.0.113.0/30 is subnetted, 1 subnets
O        203.0.113.0 [110/2] via 192.0.2.2, 5d18h, GigabitEthernet0/1
```
4. Verify underlay interface configurations
```
R1#sh run int gi0/1
Building configuration...

Current configuration : 116 bytes
!
interface GigabitEthernet0/1
 ip address 192.0.2.1 255.255.255.252
 duplex auto
 speed auto
 media-type rj45
end
```
5. Verify tunnel (overlay) interface configurations
```
R1#sh run int tunnel0
Building configuration...

Current configuration : 177 bytes
!
interface Tunnel0
 bandwidth 1000
 ip address 192.168.100.1 255.255.255.0
 ip mtu 1400
 keepalive 10 3
 tunnel source GigabitEthernet0/1
 tunnel destination 198.51.100.2
end
```
6. Verify interfaces are up/up
```
R1#sh ip int br
Interface                  IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0         unassigned      YES TFTP   administratively down down
GigabitEthernet0/1         192.0.2.1       YES TFTP   up                    up
GigabitEthernet0/2         unassigned      YES TFTP   administratively down down
GigabitEthernet0/3         unassigned      YES TFTP   administratively down down
Loopback0                  1.1.1.1         YES TFTP   up                    up
Tunnel0                    192.168.100.1   YES manual up                    up
```
7. Repeat on remote router as needed