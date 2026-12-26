# Nextcloud34 Client Push to IC isolated qualification

Date: 2026-12-26 UTC
Owner: OC
Environment: isolated builder isolated IC harness against NC disposable disposable hypervisor VM1902. Production IC, production storage and catalog unchanged.
Selected IC source commit: 8d762ccd06391eeaabfae8d70f4d6ee55de45d87
Fixture: VM1902 Nextcloud 34.0.7, notify_push app 1.5.1, common Nextcloud OCI index digest sha256:5e1f3d4f8b4a94e3c1af4a8496c6050af7d9d648955fb86c4088e5cfbcba72e7; Notify Push 1.5.1 daemon digest sha256:e83fcaf20a13fa7035330a1c5d71a5b9ea8e5bb513151a29b2922a08ccc1f68c.
Disposable trust: public TLS certificate SHA256 8941851004283b4581b92b30c2004eeca1ab3d9eab008de8db1a6a05dfe1872a. Principal nc34test; app password in mode 0600 file, never recorded here.
Initial state: notification floor 6, WSS authenticated, board coverage ready with 2 active boards, initial OCS snapshot yielded zero new events at 09:40:15.278Z.
Single fixture: board 2, stack 5, card 6, due 09:44:06Z; NC independently read OCS Deck due notification ID 7.
Live IC observation: WSS invalidation 09:45:00.743Z; exact OCS reconcile 09:45:01.314Z; isolated source event notification:7, event evt_1a8abc3b29321dce7320a05fffe1be43efd2ab10e48df0521fb27ba6cb3c4c37, subject ref board 2/card 6/notification 7. Errors empty.
Replay: forced uncached OCS snapshot saw two notifications; inserted 0, duplicates 1. Stored source event count remained 1; dispatch attempt count 0. Dispatch disabled intentionally. Recipient delivery and production rollout are outside this receipt.
Evidence SQLite SHA256 b4c4d460f9ebd612d7c9c0bd698264a7f8c39908802cc15731d6a56330268d1c.

Public copy redacts host and network labels. Private original SHA256: 764c3a33f332cf21cc03e6ce50d17459ccdab782422b5a82d5807fe810e3c2f2.
