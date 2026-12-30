---
title: "Basic Device Security Config & Verify"
linkTitle: "Basic Device Security"
date: 2026-12-05
pinned: true
---

## Purpose
- Similar to the Basic Device Setup guide, this page is a good checklist for the basics of securing a cisco device
- Some topics have more in depth configurations that may or may not be needed
### Enable Passwords
- Setting a password to prevent unauthorized access to enable mode
- Even if local logins are configured on console, or a user has authenticated via ssh, they will still need this separate enable password to enter privileged exec mode
- Using `algorithm-type` keyword lets you set more advanced hashing algorithms than the default `md5` hash, so bad actors can't get their hands on a config file and reverse the hash to plain text
	- `scrypt` is the best option
- The device will only save a hash of your password in the config file
```
enable algorithm-type scrypt secret {password}
```
### Local Usernames and Passwords
- Creating usernames and passwords locally on the device is a good option if you can't or don't have centralized AAA server like tacacs+, radius or ISE server on the network
- If you can use centralized AAA server you should
- Even if using central AAA server you should have a local user account as a backup if the AAA server was down or unreachable
- Same as enable passwords it's good to use a more advanced hashing algo like scrypt
```
user {username} algorithm-type {hash-protocol} secret {password}
```
### User Privilege Levels
- Setting privilege levels for users allows you to configure what commands a user can run
- 0 is the lowest level allowing only basic commands like `ping` `traceroute`
- 1 allows all command in basic user EXEC mode
- 2 -14 allow you to set custom levels and define what commands the user at a given level can use
	- Still can't access config mode
	- Drops them right into a version of privileged exec mode that sllowsco
- 15 is full access allowing privilege exec mode config mode, debug, everything
```
user {username} privilege {level}
```
- Setting custom 2-14 levels commands, repeat command to allow more commands
- Def need to test this before giving user account to remote tech to make sure it's working as you want it to
```
privilege exec level {level} {command-to-allow}
```
### Console Line Security
- You can require local user auth on the console line to prevent unauthorized users from connecting to console 
- Configure a login timeout
```
line con 0
  login local
  exec-timeout {minutes}
```
### SSH and VTY Lines
- SSH requires
	- hostname
	- domain name
	- generating a crypto key
		- rsa 4096 is a good safe choice
		- some devices do support ECDSA which has smaller keys and quicker handshakes
	- creating a local username and password
	- enabling local login on vty line
		- Devices support a set number of vty lines. Example `line 0 15` allows 16 vty connections at once
		- Best practice to configure all the same so none are left in default
- You should also enforce ssh version 2
- Optionally configure access list to allow login only from certain ip's
```
hostname {hostname}
```
```
ip domain-name {example.com}
```
```
crypto key genrate rsa 4096
```
```
ip ssh version 2
```
- optional acl config
```
access-list {acl-nubmer} permit {subnet} {wildcard-mask}
```
```
line vty {start} {end}
  transport input ssh
  login local
  ! optional acl
  access-class {acl-number} in
```
### Native Vlan Best Practice
- VLAN other than 1 that is configured as native VLAN on trunk links
- No SVI or ip address range for this VLAN configured 
```
vlan 999
  name BLACKHOLE
!
! On trunk links
int {trunk-int}
  switchport mode trunk
  switchport trunk native vlan 999
```
- VLAN 1 is used for various management protocols, so offloading VLAN 1 from trunk links helps avoid any congestion in vlan 1