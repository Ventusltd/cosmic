/* Drone View: land and sea on the slate ground (lane TF1; orders VR-1 and ENGINE-1, the ground; owner 00:53, 7 December
   2026: additional views as additional layers, the stylised grid untouched).

   When the slate ground view is chosen (PILOT.groundStyle('slate'); the default stylised grid never calls this), the core
   paints the ground a dark slate that lightens into a haze at the horizon. From 10 km up this module adds where the sea is,
   under everything else (PILOT.underlay): the sea a little bluer, the land the core's own slate, and a faint line along the
   coast. So the whole country reads as a map before imagery loads or where it is switched off. Imagery covers it.
     - Height: nothing below 10 km; fades in to full at 25 km (the coast is good to about a kilometre, a few pixels there).
     - Where: the coastline box, 47.5 to 62.5 N and 13 W to 5 E. Outside it the ground stays the plain slate: unknown,
       never sea. The sea fades out over the last 0.8 degrees inside the box, so its edge is never a hard line.
     - Only in the Satellite view on the slate ground; an on/off entry for the views and layers panel (PILOT.groundViews).
     - Said: "Coastline: GLOBE 1 km land mask (NOAA), approximate" in the credit line while it is drawn.
   Data: the GLOBE land/sea mask (NOAA NCEI, Global Land One-km Base Elevation; public domain, United States government
   work), read from the global-land-mask 1.0.0 package (MIT) by pilot_ground.py, which writes the COAST block below.
   Loaded by B14's loader the first time the camera climbs above 9 km (pilot-need.js; a pilot-lazy meta in pilot.html),
   so it is not first-load code; the offline pack keeps it with the other late modules. No button, no panel row of its own.
   Handle: PILOT.groundLand = { stats(), isLand(lat, lon) (true, false, or null outside the box), on(), set(on) }. Apache-2.0. */
(function () {
  'use strict';
  var P = window.PILOT;
  if (!P) return;
  if (!P.underlay || P.groundLand) return;
  P.module('ground', { version: '1', owner: 'TF1 (under ART-1)' });

  /*COAST:BEGIN*/
  // built by pilot_ground.py from the GLOBE 1 km land/sea mask (NOAA NCEI, public domain; via global-land-mask 1.0.0, MIT),
  // mask sha256 ef089657594dcdd5; 47 rings, 3994 points, Douglas-Peucker 900 m, rings under 30 km2 left out (do not edit by hand)
  var COAST = { box: [47.5, -13.0, 62.5, 5.0], q: 500, rings: ["mxo@bbDBKq@i@?y@UCGWWIi@p@BKa@OSe@GNm@S`Ai@aAq@F_@a@q@FcA[[a@NOa@OP]gA`@WQcAFGGGFy@Oa@FO_@q@?}B^qAP??Ye@[Qx@Ga@g@XEUz@O?q@f@QXq@OsBNGVaA\\C\\m@IcAPq@Qq@eAK]m@OaA}@m@C|@e@JS[Bm@y@VsAiAwAd@t@_ATDFi@Yi@GYFGq@y@GmCOOFaAOcAQO?aAFkAh@{BbBwDy@q@XkH^{AOW?{@SBY_@GV]CPXQp@WFNh@i@a@PO?cANWYaA?{AOq@?cAXqAi@q@QuB_@HNQ?y@[]wAxBNa@OON?h@cAhAmD[Km@l@FYGa@RSl@B?i@c@C]c@FQGy@\\BJSa@G?QXGYW`@?Rt@|@aCq@OHYQa@GkBOq@?mDYcBPgE^uB?o@Xi@NeCsAsBg@sGcAsBPgEoABm@u@Wq@IuBWWGsAu@gB{A?aAh@MSFa@m@e@SJNtIHbANVFbBOX?hAMd@LyCMUc@TQV?bAWhAp@XY?P^QFDLRC?YNGGVNHWVNPOhAOF?y@YOGa@Nq@SKUROxEh@^BnAKMFGGi@]CS[?cAYHXi@Gy@YNNwDaAcCa@QDfBEmAKK{AQST?V`@p@Ip@`@p@W??h@QFFOOi@?{Aq@q@N?GiASUGh@e@ShA{@?yAq@uB[[YF?h@B]P?Ut@S[FQq@_@GVF|CKTKgAB_C]JOhAa@`@Xa@NqAZK\\m@y@{Aq@i@a@kB_Bm@{AG{BkBa@Fq@i@iA`@{AI_Bt@kBvD{AvEG~CYbBHjCQPPNQrAFNO`@?^N?GdCl@fArA^Rl@h@`@Wh@Fx@Gh@kAzAGx@Fx@a@Q?WqAsA{AeD?Wm@UsBX_EjCe@d@FPOFFNG`@sAbC?h@aA|BaA`AN~DNVG`@FV_@p@JvA]m@?y@Xy@a@qGjBgDOeDVaAaAf@sE|FkBz@q@Ie@c@GsAKK_AbEi@FO`Aa@p@gBt@[\\Gh@]Bm@|@G`Aa@p@?h@_@h@FNQ`@?x@OX?`Aa@`A?p@OPh@h@SMIh@Oa@i@h@GWkAzB{Bx@aAGq@bA{AhAOGQ`@WFa@YsAbAg@YYp@i@Ni@_@aANi@h@OOe@ZWx@Fz@UMS\\NVWp@i@`@q@zAyB~AKl@_@N?h@Q^F`@GzAy@jBObAFpASC]\\Ox@FNGrBVh@JLHQB\\f@VX~Di@bAFF?jCOXFrAObCQ`@Px@a@`@N^m@\\_@p@t@gBG}BNOF{AXy@YOFY_@iAGkB{@a@Oy@aAkBGq@^sAi@uCg@sAY?a@bAGbB_@f@FPG`@Me@eAMFr@ON?VbBrHBnAUoAqAuCFiAOa@Iy@Hi@Q_@PsAa@YsAuDc@m@QVW?a@aAa@Fc@[a@cBoAgB{AQ}CuC_@`@cAYiAaAq@N?Od@KcAkBwA_Bg@?Y^wA\\?Xy@`AFh@W^F`@GzAVh@GbBOVV`@H~DQp@GpAFrAOh@GzAh@bCIx@HX{@~DPfEh@`@?xA^O?h@WGGh@hA|DGdCFhA`@ONp@XN?`@^h@OVNjA?zAO`@OYNuCe@m@K\\?i@OGQ{@i@_@u@wACt@XjA?^QP?x@zAvDW?q@sA?YYOGeCi@iAGq@JU`@PBm@iDkECRf@x@HjAMKKR?h@XhAQX?rA_@VFa@QOXYOW?aAe@]}@CQi@?q@qAsB?a@q@{Aq@kCmBmCW{A?q@y@kBqBoAKJFp@c@\\{@kAOHWa@e@CFdCON?VNzAGp@YX\\b@Ru@X??z@On@N`@?h@SCEZHdBp@rBI^PzAQXH`Aa@Xh@p@GhAVXG^NPGNN?O`@?pAzAjBm@CYg@c@RFFa@bAFFGx@JRl@BHp@^P`@hAcBqAGf@QFHPY`@Rb@XWRb@[Km@\\Op@?zAQVfA\\RR?`@NV\\Lh@{ABt@RZH_@JRGi@ZSBR_@jA|@R?PpA{@Tv@Gf@F`@OXRERd@g@jAZRt@oA`@OC}@Np@PFNWd@ZIXH^i@z@RZ\\KBURD?{@x@y@PkBRCFVd@u@Ny@p@a@q@z@?Vg@jAFpAa@p@Jd@TK?q@^a@Hy@VYOzAq@bBx@h@Gp@Qh@g@NIx@t@\\`@aA`@NFOF^TKe@fA}@RJvBx@Oh@NRk@?cA\\[JJOh@Fx@t@ZR}@jAqAG}BR]JpBOVXFcA|Cd@d@`APd@UBe@`AHCMXO?q@}@iCNGV`@Pq@JRGp@FX\\l@ZEGiANYGOFq@g@iA?Yb@|@t@gBHXQh@i@x@XbBRJPOf@x@\\]Gq@Nq@XOB}@J|@a@p@?jBh@jATRJK?YNGGaAp@YJm@Bv@Of@WPFbBRRNOr@p@NYCd@VXFa@WmCJCXh@Ju@]m@d@l@Gh@NxATCN`@CwANFGFNPGx@`@Na@h@XrBGrAl@nAZe@Fi@Oa@FGGi@VyAOi@Ni@P?YOFa@g@cBVsAFh@OX?h@`@x@Fp@N?Wh@RtA\\Kx@sANcCNQHaANGq@}BaAaAi@sBa@a@Wq@FGGa@UB[[gAyBtBdCZu@XrBZBTl@j@\\P^R[?a@Wq@VFPrAYXl@j@JKO_@d@UJ\\GVNXTCf@x@\\C?^VXHNINT\\d@Si@a@x@?Y{ALKRdATKpA`Au@gBfAt@N_@N?C|@vBnBd@K}@e@JKaAy@\\KER~AvAd@Km@_BzAxAh@?JK?a@XG?OYaAy@kAJCd@d@`@pAtAhBbAF^^dC?x@rAjAFR[?q@Oa@?{Au@mAY?e@b@HXMJCe@gBeAa@FOa@y@PaAa@e@m@OiAUMsBlBsBVMK`@a@GW]e@e@KPIm@}@UC_@iA?a@sAkAGONGWaAFQ`@zAj@\\Tb@NrAXFp@jA|@t@zAFt@m@GOZoAaA`@a@i@u@Kp@O`@{@?_@cBf@|@}@fAS?y@_BgAa@p@Fy@aANi@_@W^s@?PWh@?BScBmBpCxB`AYJK?q@KSq@`Ae@CbAq@VsAXGIGPOZcDCrD_@jBNjAt@ZlCi@Vh@XFl@mAN?FkAPW?QQ?t@m@X?FXRu@\\Kt@b@NrAbAh@Zt@bBV~@fAZ|@h@Fx@p@jBaATJU|@q@?c@\\F`AZTbA?x@i@l@_Bb@m@d@KB]~@BVg@Ce@a@GW^kBp@u@gB?a@^_@?q@p@cB?Yh@_@`@cAFy@NW?q@SUi@Py@YU|@m@\\k@e@p@_@VcA?i@Wi@b@Dt@oAGYPOcAa@LSVNRKHaAYi@WcB]Re@m@XW?i@YWF}B[e@a@`@}@S`@a@?kAYWNWH}BIi@HsBQcA\\\\Fa@Rl@WjAFbBTZNy@N`@TCa@`AVh@fAl@^GlBbCjBXh@p@hDkEW?J]`AP~A_BGi@Fa@iAWZ]x@NFh@z@Oa@`@t@UOy@^WuAiBgASrAy@?Yq@y@YsAWGJKp@`Ax@aA`@NR~@l@l@d@UOy@YGTC^p@\\B?x@Np@p@G[ZUCLd@|CFR[Fq@Ga@Je@\\fAp@x@fBdAXi@nCuAp@}BGOFi@Wa@\\CR\\Gx@N`@Ox@_AdAeAd@t@xCbBkBNN\\Ky@jBa@bBWN?`@`A`GGtBa@x@Fh@ON?`@T]ZCGFFh@x@|CGrANVyAkBIjAPVF`AsBjAIp@HXQNX~DfBMZ\\[BUl@Lt@ZKGYF_@h@YGGFy@x@i@?YXWa@q@N?L\\Zu@OY?i@}@_BZJh@rAh@XYFLRf@Od@RzA~CGn@h@rA^XTl@x@f@B[OQF_@Gq@QQ?g@h@q@Se@YNm@m@WaA?y@Oa@IiAPq@?YQOHa@IWXNBt@`@Wx@VlAwA?WOOB]|@fB~@d@Fa@FNt@m@KoBZt@Ct@h@GlCbA~AnBh@rBG`@f@p@h@zAGVFdC`@?Op@p@h@Fp@^NG`A`@p@Y`@GhAx@PXjB`@`A?h@p@FI_@HmCl@]j@B?p@`@p@Bd@Tu@^OKU]LHQIy@POGmC^VOz@?VNFOp@JTTw@RSRJXcCq@cAFqAWcAcAWO}BN{AKc@Y^SKXGFa@i@g@l@JNq@Fx@t@gAOkB`@q@CeAb@vAG`AOFd@t@l@CVaAGYFq@SBMSPkAQWHy@URSSQmCtCeCGq@rAkBNwEGkAO_@Fi@m@Ke@e@q@eC_@a@V?FaAq@mC?i@_@y@{@i@Oy@y@qAOq@MMOh@SKV?Ju@TBVrAh@^Xx@f@Xt@nAfAj@FrAzAjB?p@ZBHXVGP^fBCIPXp@Op@^lC?jCq@lB?`AP^a@fDNVG`@Np@Gh@XjBGzANhAd@BNh@`@_@b@EHOQOB]FX\\JW`@hAbB?x@a@hA?bAxBl@rBIl@vAh@`@VhAjA`@?jANNGh@x@G_@^Vh@G`@lABl@ZPrA`AXNV?`@h@Vh@rA?x@x@h@i@`AnAbEx@GXVZc@_@}Be@C]u@`@aAGa@NWF{@l@m@x@O","skm@paB?a@oABBSTCQq@HOi@Gh@QQOXQF_@_Bd@Cm@RRl@[O{@O??iAQ??a@LKFVJSGYFOa@?Tm@Zt@p@h@O`@F`AOp@V??W`@a@G}BFo@a@i@BU\\TOa@Fi@QWHi@NG?shFuvCCQ`@KCB]iPBh@rA?x@[l@e@BG`AnB\\bBx@|CXjBf@JCBu@D~@rEfCnBpBtCvEXGIN`@NFh@Se@Y?Cl@JTr@Q?W^V|@eAHaAVcAXON{A`@sA?aANi@YyAXFNp@?zAO^FXOV?jAcAzBg@lCQFFFOX?x@N`@?f@TTVGS_A?iAzAy@?aAp@uB?iAa@{@BS\\RVrA?bBO`@?p@V?PcAFz@Op@ZlA|@_B?qAPa@Ga@b@u@\\BFbAG^N`@G`@iAxAYtC]Sc@t@NbBGnDdAfCvAoCGQFi@Wy@p@_@?i@Va@GcBy@i@N{A`@g@Fq@GcBRUd@Ja@h@PNETTUOr@VIWh@Ip@_@`@?`@h@^?`@Vh@Gp@Fx@a@hA?p@_@zA?p@`AxFGp@V`@PrAbC`HlB|HNhAGbAx@pGFlCNVGFXtBhArBFx@fBSzAh@jBQ`@_@CRJJ|BX^q@Hp@pANLc@hAkACKJJi@zAH^rBzA|C|HXbBIx@p@lD?tBPpArBjG?f@`@zAzDxBf@YTu@FyFF?`@`GpAdC`@dC?p@Xp@YV?`@q@zBGnJOzAa@`AF|C\\\\RE?XWFBd@q@OeCbCe@Cc@eAoAd@OjBNxA`@`@N|BOF?h@QFFFGjAGf@a@p@H`@Qh@t@BL}@Z]x@Gp@h@Pa@zBa@JKGWp@{@OO\\B^i@fAc@YQJc@H^hAW`@VhAG\\Sa@YBKp@VbAOINx@HXVXW`A?Rm@p@a@?YXWQa@`@g@GF?p@N^GlCXh@F|CGh@e@\\a@a@SRNh@Gh@NFGXXNJd@ZC?VOFF`@Gh@`@?GV^HCRSB^ViAh@\\fAi@a@]\\NF`@hAO`@Fh@h@NN`A`AjAO`@h@Ne@d@SCGh@e@t@u@JQp@u@|@WGURHp@U\\OYUD?`Aq@F`@bBa@h@`@VF`@G`@h@zACRUCHNY`@Nx@XFG`@JKNNh@y@Pp@j@B?VOPNNWFFp@OXGjBRRVG?Nl@C[l@UC?XPNU\\g@?Eb@Ph@VNO`@FrA\\d@JMGh@Vp@KTGQUJHHQVXh@?h@NGNp@?^OPFVLTRUGp@^NGPF`APF?Xl@d@f@Qh@`@p@YPPZK?{@WON{Ai@{AFGOa@FOOOFYWWFOQs@PPN`At@l@Ce@JBBSWWGa@NGOa@h@`@Ii@\\gAJv@OF?f@VrAWXFFGVNp@OHFVKJe@KF`@l@CCb@RLPkANN|@CO_@q@a@?y@NOXmBl@[h@FRRWbAf@~E?bAHf@^PFq@Gi@`@cAOWp@sB|AoA`@GX`@RMFiAGkB[UQXa@??Q\\KSm@Yh@[Kx@i@GYVWGaAe@BKMFWl@}@NFd@e@FcBWi@^WPuCi@Od@BdAgAGiAYGW{@a@WTCx@hAB}@VG`@cAu@SGa@YPBUOOX?Ce@ZTON^N?XLJFONVTKJe@p@W","agq@zqHUc@PQG_@a@YYq@XWGcAYOPOQq@FQSSSJRu@XXRMCSZC?q@Se@KBNi@GONOaAy@`@?Qi@_@?Na@OsBVYGOFO}@_AKL^cBGQN??i@c@[a@VKc@NIGiAVq@SJi@i@SBVW?YW?N_@OGGkA]e@y@Wm@t@GuBUKGXKm@l@J`@`AZSOoDQo@SJSe@QsB[b@BSe@m@e@JJ[\\CGa@FkASDMU?y@Oq@e@KOa@SnAa@INaAW_@?a@Yy@Gy@F_E_@{@Bk@b@ROi@F_@e@w@gBTXGFa@l@m@l@CYy@c@UGPe@gAp@`@GmCf@aAGkAWW^{AKe@y@_@Kt@a@NF`@m@R_@h@MUXGGWFaAm@EeCkCq@QaAX{AsAy@?m@e@Sm@mBy@Wp@{AOi@FyA`A{@OSd@Gx@URc@CFOa@q@Ce@O`@i@?a@a@WFG_@i@FURGp@i@p@uAl@I`@Ga@i@GOWOf@q@O]nB}@T}@e@?i@^aA?cBS]_BxC?y@`@_@?cAJSFVRm@iA}C}@[q@N]u@KRU[`@IOyAFi@VY_@WFYY_@c@e@_AJHNQH?f@P`@Ed@_@q@q@Om@ZFPKJUUKl@m@St@aCrAWh@p@dAoAm@KOa@a@XOa@i@OO^cAP_@h@i@Fe@dAFFGXPFIrBfAjDoAm@y@gD][g@?m@t@FXGFJJ\\u@^G_@VIp@SJGOm@l@?XaAx@Qx@}@UKLClAcBWe@b@Gp@Y`@PXF`Ai@|BNVOjB`@h@VlD`@XGdCYhAl@Jh@p@t@\\FrAWp@Fp@Vh@e@MmA_By@gE]c@SZ?p@a@zA?h@y@p@a@fEPGB]l@SZgABl@WNQh@`@XGFNh@OVNFGh@nAd@pA{A`@Ph@YJJW?QX?`@JJ\\m@?VNH?Vp@`APp@GPgAqBSBJfAm@gA?W[SgA|@Kd@a@Qm@d@`@x@Gp@^XWVVNGh@\\LVq@l@b@Kd@C[O?Y^Fh@[BM\\Ph@^FPxA^`@WPGzBbBVGXVFFXGV`@FBd@d@[Jw@RfA_@Fl@JZ}@OO?a@NYNHC|@d@m@G|CNF?p@`@aA?a@`@_@Yp@Fh@GVXGQp@FhA`@jA`@VBd@d@KNsAVW?a@OG`@q@a@cBTBJUi@g@`@?QG?YXOYYOaAJKXVB[i@cBNISc@l@JQ`@`@FRl@TERl@\\SGNVXXdC?VQNz@h@IXXVONVP\\vAZ]Oq@NsAP?Qx@TDBu@Va@?rBJJd@m@Po@I^Hh@{@`AHjAQ`@X^?`@i@bB?jBnAl@FV|@Ty@VKt@QOKBBTi@QJd@g@NIrAX`@ONIrAHhAQp@Px@a@|BN`ATBJm@h@y@a@jA\\t@b@CHpAMTKMNOc@u@M|@_@h@V`Ad@d@C[RUXh@fB\\Bu@O?GVa@a@GXMe@WGFWi@Qd@mAN^XWCRJBNi@XjAd@UIaASBSc@R]x@`A\\[?a@JK?N\\CFYQO\\KKnBpA`@HkAi@qANkBG{Al@MBl@\\LNkARd@GrANf@GzAPbBfBJZc@XkAB}@B|@Yx@Xz@OzB^OF{@X?OPNNYX?pAPGGbAJRZSOQNa@XGFy@NGKl@Xq@RZObAh@h@Ia@PYQq@L[RCNcAGg@i@Y`@WWq@Re@Rt@?h@\\CNVLc@QIXWQQPGF_@Gi@YGy@sAJSh@VB]d@Sh@`@RUK[Y?S]JKPVb@c@WgKGcAQWHGIcBPFBd@FQNXPGGsAf@p@d@SOp@QI?z@P?Be@JRa@x@PP?V^X_@zBFPd@Jb@|@v@t@NGx@jAJEGsBTCn@zA`@G`@x@VG\\RFXGhAl@t@RCp@dC`@^?h@d@fABu@QQHy@YaAFa@_@?IaAHYQO?a@KKS\\?a@^OXcBa@uCd@t@JC?i@a@a@?cBq@y@HGq@a@BKm@KG{@YW\\RVWl@JGkBNi@BmATdAQVPdBG^p@p@Qp@?XPNQNPFVzAGPVp@?pAOHFpA`@Xa@VP`@QzA\\l@dAJ?^p@lB?zATZJKF{AfAKN^FWN`@BgBLUJJGrAV`@?pA[t@m@TRCd@l@FpAm@CCd@p@jBFx@x@HGf@OHJb@vACG{AY?Pi@?o@MZKKXi@Qa@XOQi@HWY{A?q@`@i@]RKKCaDRBPx@?h@QFbAXIV`@x@NlC`@`AGHFVXP?^N?B}@l@t@Bt@Wy@UJNFG`@PX?^RTJCC]l@CCu@t@BOy@i@a@FGGYRc@p@V\\eAG{@QO?i@g@cBFy@Ya@PGa@q@YcBHGIq@PNNr@?x@Xp@Zl@T]Ix@XPOVVh@Fx@PFBm@Z\\GFNNGXJ|@Pi@ZJHp@IX\\nABUO_@FYG{ANGa@kAHWi@i@FOG{AQy@OGNkAg@cBa@?`@q@Qi@p@Fx@xEbAtCJJB]a@yAGcA_@aABu@Bd@`AzAF`Ah@zA","mkw@jyES}@YIFWWGFGS]UBXOGQFOY?Fi@g@XMb@SSNq@CeAWVQOSl@m@ZKKNYSLU]t@J~@}@Ce@e@Th@i@?i@a@GVWOQ?WSUa@FCnAOOFGG{@NOGWFY]]KDCb@G_@u@Z?XNFG^JnAKK?y@Oi@Q??y@eAJJ}@SUQx@K[WG?a@YG?Yu@uAYp@o@q@s@Nk@dAf@x@jAhE`@^NtBh@xA?h@RTFYPNl@}@JJJc@XIY`@?`@a@FGh@_@`@RRFY\\DB]t@l@a@NKl@Oa@Ud@F`@Op@l@RJc@FVOp@JJPO^h@PYf@G?iAX^`@GCd@VN`@y@?aANq@GQNGBu@HNRKGzARJTc@INHx@^`@Pp@YNB\\TE","iuv@l{DBe@_@sAi@_@Gi@e@e@]JHWa@{Au@e@KJItBXx@FhAWPFNM\\Wq@]b@D~@j@]O`@Xp@]]SJC~@QQa@h@_@O?`AUe@c@S}BFm@l@GNFPiAhAF`@GNZCh@jAl@]B]`@`@d@[Zw@\\La@Na@p@h@p@_@GF^a@r@Gn@q@`@G`@t@Rh@{AJBC~@h@G^i@SRFNG`@aA`AR\\V?PWCt@ZJBm@p@Yh@kCu@CSe@VOOYp@i@Gi@x@iAi@zANFHh@RB|@gA?Wh@Y?i@OWh@NQcBF_@SCCUFa@x@_@u@u@e@Bz@q@QcBP??`@l@tAFOx@p@","}n{@bsEBm@KKa@FO^a@OST?n@MSk@|@i@X`AsBaAIZ[XNl@e@C[e@KKm@]ZB}@y@|CJoBSCOh@IQWFaChCBT`@IrAyAV?Te@Qh@Fp@[UU\\?x@KSKJ?`AF`@NFWFGq@KC]vA`@zAQVXNGbAJl@x@?x@^t@uAOx@OFFhAV`@SnBd@KZ}@Ct@NF?_@X{@GOFq@Vq@?y@Wq@?y@e@UKJKfACwAZm@l@K?y@h@Y","ymy@vg@?Oy@Ns@a@OPCu@JMi@XSUBSy@Xy@kAQX[CBZSCJ\\y@IRu@]m@Dd@MJWaAURHPQVFPSBKwAa@FNXKJq@sAKJFXXNIPh@p@WFKZQ_@GVOOBRa@F?XNXGVTJB[N?GFNx@`@NFX}@u@Y??N_@OQ^Og@a@NOa@e@JX`@GbAZZTCRt@d@]Qh@_@XZd@\\BGf@RLJMGWFOOQN_@GYXFYi@~@KFy@FXFYJTGNFV`@??y@i@_@XI?aANGGp@VFGXx@F_@VIh@HFY`@\\UJBCTZCg@VFh@N?OtBRb@FOXNRKXaAQ{@XGi@_@\\e@JRGPRR\\e@GGNa@YGH_@i@YFGGGFOOINGGOi@a@t@TFYp@FP_@xAf@X`@p@GB\\l@ZRe@OW","s}u@fcESUFWG{AOy@Fq@Ya@?y@_@i@Bm@d@\\IkAaA{B}@Ue@fAFFG`@WVI|CcBzADRUBOz@Np@GNRd@TCGVF`AJDNa@`@p@Ru@GYFy@p@iAW}B`@XNf@?z@h@^Rl@\\KG{Aa@iARUd@`CFx@Gp@N?WjBt@\\","ghu@ndEBk@q@s@F_@OsAm@mAsA^g@p@i@?i@`@WOUJ`AlDp@PKRu@K`@x@?x@l@BN`@Na@rAbARUWiA{AsAJwA\\fARJLC?a@b@e@\\LGFFN\\\\VF","qxs@rtCUu@?a@POIq@Wa@?a@Y_@?Yg@a@YiA[JkA{AKB?`@Ud@aAYSLNbB`@`AjBrA^pAt@\\`@Gh@p@","cox@|wA_@q@Md@[RKm@YFFp@X`@U\\GYST?VNFOp@FbBq@i@F_@SUULG^O?q@tCNjBd@l@p@O^Vv@KNq@OGIy@d@CT]YuDWi@ZCl@m@Gq@","qcu@raDKgB}@KYh@Oi@a@`Ai@Ou@ZWh@QjAh@pA~@d@x@y@p@Fl@e@Vy@","wnu@rzD?a@y@Oe@eAgB_AsB{Be@JjBxF|@t@PiAJ~At@|@rAO","_lp@fh@B}@Oy@y@a@Gq@U[m@t@GzAWh@FVQNz@bBQP`@hAGXb@l@CoA","swv@xdFBoBKU]d@?rAKB?sAy@FC\\UJJc@q@a@Ga@SKCZQH?^Sc@Sl@Q?FNONObARt@x@a@bBh@lBi@","kcw@r`F_@XBe@]BK[JMP`@Je@oAu@KBFh@WF?XURa@i@SLGNFVp@bAOF?`@Y?P^^PSl@K]Fh@Gh@f@VTd@JKFa@GGXQQy@p@{AXGGq@V?","_v{@`lE?OO?[Rf@y@?i@c@KYx@BeASKY`ABu@[e@]l@XVsAz@Op@ZRLe@ZC[\\Jd@dAU{AjAH^ZB\\K|@mAXF","w}z@vpE?_@q@NKJFNYHBt@OkAKBCd@GWgAZGPFf@_@p@Fz@Ue@GVSC?jAl@ZpAkBXFZ[h@cBXQ","kaz@hc@Bm@WFNy@S[a@N?Wa@IOXOOi@^NaAwA\\H`AQVvAd@`@WCZa@Pl@b@h@?FWh@?","glq@qzBBu@Qa@FO[m@URGx@q@r@Gn@FrAWPNF?`ANx@d@JT[YkBNQ?_@h@Y?q@","}h{@fpEQa@eAKG`@OFQbBWVQlCzAq@FOGcBx@q@","gwr@grCCgAoAoBy@Gm@l@fB~Bp@X","_lx@~eBg@sBIVq@NSd@Gx@YXF`Al@\\L]IOnA}@","irs@hvHcB_@?^QFWWURGPPNIzAPNGrAf@h@HQIuCv@CE[","kgz@h]BSOWNa@Gi@S\\a@q@OVC]UDOi@e@RGh@`@`@UCKRNFH`@~ARFX","asz@}uCBS]KSe@h@YYWKm@cB?KTBRZKKRt@CqAh@JZdASi@`@XNONJT","ulu@t|C?a@_@PIYiAXBZi@Xi@jBTZNG\\[Fi@|@KTw@","urv@heEBe@O_@m@UGXGQULObBt@lAZ}@XO","w_o@f`AGq@}@BGNFXONGx@Np@Oh@JJh@_@ZJGa@N_@WI?_@","wi{@wxC?QSCNOCe@kB?K\\?p@JRJST~AJC?{@N_@Gq@XVIXLJ","acv@fwEGW]BOi@Fa@SSMJGOFi@WOGVNPG^Vz@GVFhA~@LC]","_aw@vcFBk@O{@YFF`@KJOy@MJHr@QF?x@ONVX?VTBZS?i@","_gv@npEKKFi@OOFIGq@O_@YGFYaAi@FbAh@pAp@z@GFFN","yfz@azC?a@y@?i@`@]KCUSBFh@V?W`@NFCl@RC?a@XGR}@BRO`@JZ","sqv@`kFGi@IXGa@K\\Ga@Fy@i@a@BSi@x@OOKR^FHx@b@BPh@","}~v@t|DBc@S]sA`@Wa@m@Cp@`@GVR\\zA?","ujx@x{ABc@KMYX[KSm@QNGW]RT|@R[B~APi@NNh@G","ygo@|qABgBqAa@G`@p@hA?`@VFBT","wxx@nsAu@}@Fy@Ga@OGFOa@i@Fq@KM[TVV?`@`@hAMTWi@KJNX?^RKl@vA","}vx@l~AC}@m@]KJNz@W^?Xd@Z","qzx@fyAGa@m@t@SvAQa@SBVXF`AT[ZCHi@YQ?W","ucz@f[IWSRNcB_@OFp@YFGVP`@Qh@TJ","guu@tbEi@aAOFy@y@MJl@~Ah@NFg@JJ?`@","ax{@zfEC}@]UGXBe@W?Gx@Vx@","oyw@|bEBc@Wq@q@a@GNf@bAHp@JJ","gqz@_rCBKe@]u@|@t@d@\\]Y_@","k{z@qyCBm@w@CDd@Qh@d@b@"] };
  /*COAST:END*/

  var LOW = 10000, FULL = 25000, FEATHER_DEG = 0.8, STEPS = 4;
  var SEA = [10, 40, 70], SEA_A = 0.5, COAST_RGB = '156,219,255', COAST_A = 0.22;
  var CREDIT = 'Coastline: GLOBE 1 km land mask (NOAA), approximate';
  var M_LAT = 111320;
  var on = !/[?&]land=0(?:&|#|$)/.test(location.search);

  // ---- the rings, decoded once: [lat, lon, lat, lon, ...] (Google's encoded polyline at 1/q degree)
  function decode(s, q) {
    var out = [], i = 0, la = 0, lo = 0, n = s.length;
    function num() { var r = 0, sh = 0, b; do { b = s.charCodeAt(i++) - 63; r |= (b & 31) << sh; sh += 5; } while (b >= 32 && i < n); return (r & 1) ? ~(r >> 1) : (r >> 1); }
    while (i < n) { la += num(); lo += num(); out.push(la / q, lo / q); }
    return out;
  }
  var B = COAST.box, RINGS = COAST.rings.map(function (s) { return new Float64Array(decode(s, COAST.q)); });
  var NPT = RINGS.reduce(function (a, r) { return a + r.length / 2; }, 0);
  // the sea's feathered box: STEPS rings from the box edge inward, then the inner box
  var BOXES = []; for (var k = 0; k <= STEPS; k++) { var t = FEATHER_DEG * k / STEPS; BOXES.push([B[0] + t, B[1] + t, B[2] - t, B[3] - t]); }
  function onEdge(la, lo) { var e = 1e-6 + 1 / COAST.q; return Math.abs(la - B[0]) < e || Math.abs(la - B[2]) < e || Math.abs(lo - B[1]) < e || Math.abs(lo - B[3]) < e; }

  // ---- local metres: the core's equirectangular origin, read from two points and checked on a third
  var LX = RINGS.map(function (r) { return new Float64Array(r.length); }), loc = { ox: NaN, oy: NaN, kx: NaN, ok: false };
  function local() {
    var a = P.fromLatLon(0, 0), b = P.fromLatLon(0, 1), c = P.fromLatLon(10, 5);
    var kx = b[0] - a[0], ky = c[1] - a[1];
    if (a[0] === loc.ox && a[1] === loc.oy && kx === loc.kx) return true;
    var lin = Math.abs(a[0] + 5 * kx - c[0]) < 1e-3 && Math.abs(ky / 10 - M_LAT) < 1e-3;
    for (var r = 0; r < RINGS.length; r++) {
      var src = RINGS[r], dst = LX[r];
      for (var i = 0; i < src.length; i += 2) {
        if (lin) { dst[i] = a[0] + src[i + 1] * kx; dst[i + 1] = a[1] + src[i] * M_LAT; }
        else { var p = P.fromLatLon(src[i], src[i + 1]); dst[i] = p[0]; dst[i + 1] = p[1]; }
      }
    }
    loc.ox = a[0]; loc.oy = a[1]; loc.kx = kx; loc.ok = true;
    return true;
  }

  // ---- the core's camera (pilot.js setBasis, cam3, scr), with the polygon clipped at a near plane so land round and
  // behind the camera still fills the screen correctly
  var K = { x: 0, y: 0, z: 0, r0: 0, r1: 0, f0: 0, f1: 0, f2: 0, u0: 0, u1: 0, u2: 0, F: 1, w: 0, h: 0, near: 1 };
  function basis(v) {
    var c = P.cam, sy = Math.sin(c.yaw), cy = Math.cos(c.yaw), sp = Math.sin(c.pitch), cp = Math.cos(c.pitch);
    K.x = c.x; K.y = c.y; K.z = c.z; K.r0 = cy; K.r1 = -sy; K.f0 = sy * cp; K.f1 = cy * cp; K.f2 = sp; K.u0 = -sy * sp; K.u1 = -cy * sp; K.u2 = cp;
    K.F = v.f; K.w = v.w; K.h = v.h; K.near = Math.max(50, 0.02 * (v.cam && v.cam.agl || 0));
  }
  var CA = new Float64Array(64), CB = new Float64Array(64);   // camera-space ring and its clipped copy (x, y, d)
  function grow(n) { if (CA.length < n * 3) { CA = new Float64Array(n * 3 * 2); CB = new Float64Array(n * 3 * 2 + 6); } }
  function ring(g, L, n, close) {   // camera space, clip d >= near, project, add to the current path; returns points added
    grow(n + 2);
    var i, j = 0, dz = -K.z;
    for (i = 0; i < n; i++) {
      var dx = L[2 * i] - K.x, dy = L[2 * i + 1] - K.y;
      CA[3 * i] = dx * K.r0 + dy * K.r1; CA[3 * i + 1] = dx * K.u0 + dy * K.u1 + dz * K.u2; CA[3 * i + 2] = dx * K.f0 + dy * K.f1 + dz * K.f2;
    }
    for (i = 0; i < n; i++) {   // Sutherland-Hodgman against the near plane
      var a = i, b = (i + 1) % n, da = CA[3 * a + 2], db = CA[3 * b + 2], ina = da >= K.near, inb = db >= K.near;
      if (ina) { CB[3 * j] = CA[3 * a]; CB[3 * j + 1] = CA[3 * a + 1]; CB[3 * j + 2] = da; j++; }
      if (ina !== inb) {
        var t = (K.near - da) / (db - da);
        CB[3 * j] = CA[3 * a] + (CA[3 * b] - CA[3 * a]) * t; CB[3 * j + 1] = CA[3 * a + 1] + (CA[3 * b + 1] - CA[3 * a + 1]) * t; CB[3 * j + 2] = K.near; j++;
      }
    }
    if (j < 3) return 0;
    for (i = 0; i < j; i++) {
      var sx = K.w / 2 + CB[3 * i] * K.F / CB[3 * i + 2], sy2 = K.h / 2 - CB[3 * i + 1] * K.F / CB[3 * i + 2];
      if (i) g.lineTo(sx, sy2); else g.moveTo(sx, sy2);
    }
    if (close) g.closePath();
    return j;
  }
  var BOXL = BOXES.map(function () { return new Float64Array(8); });
  function boxLocal(bx, out) {
    var c = [[bx[0], bx[1]], [bx[0], bx[3]], [bx[2], bx[3]], [bx[2], bx[1]]];
    for (var i = 0; i < 4; i++) { var p = P.fromLatLon(c[i][0], c[i][1]); out[2 * i] = p[0]; out[2 * i + 1] = p[1]; }
  }
  // the coast line: the ring's own segments, except those that run along the box edge (they close a ring, they are no coast)
  var EDGE = RINGS.map(function (r) { var e = new Uint8Array(r.length / 2); for (var i = 0; i < e.length; i++) e[i] = onEdge(r[2 * i], r[2 * i + 1]) ? 1 : 0; return e; });

  var stats = { drawn: false, k: 0, rings: RINGS.length, points: NPT, near: 0, ms: 0, credit: false };
  var credited = false;
  function say(yes) { if (yes !== credited) { credited = yes; if (P.credit) P.credit('ground-land', yes ? CREDIT : ''); stats.credit = yes; } }

  function draw(g, v, fill) {
    var t0 = performance.now();
    stats.drawn = false; stats.k = 0;
    var agl = v && v.cam ? v.cam.agl : 0;
    if (!on || !fill || !(agl > LOW) || !RINGS.length) { say(false); return; }
    var k = Math.min(1, (agl - LOW) / (FULL - LOW)); stats.k = Math.round(k * 1000) / 1000;
    basis(v); local();
    // sea: the box, feathered inward, in a bluer tone over the slate
    for (var s = 0; s < BOXES.length; s++) {
      boxLocal(BOXES[s], BOXL[s]);
      var outer = BOXL[s], inner = s + 1 < BOXES.length ? BOXL[s + 1] : null;
      g.beginPath(); ring(g, outer, 4, true);
      if (inner) { boxLocal(BOXES[s + 1], inner); ring(g, inner, 4, true); }
      g.fillStyle = 'rgba(' + SEA[0] + ',' + SEA[1] + ',' + SEA[2] + ',' + (SEA_A * k * (inner ? (s + 1) / (STEPS + 1) : 1)).toFixed(3) + ')';
      g.fill('evenodd');
    }
    // land: the core's own slate over the sea, so land is exactly the plain ground
    g.beginPath();
    var pts = 0;
    for (var r = 0; r < RINGS.length; r++) pts += ring(g, LX[r], RINGS[r].length / 2, true);
    g.fillStyle = fill; g.fill('evenodd');
    // the coast: a faint line, never along the box edge
    g.beginPath();
    for (r = 0; r < RINGS.length; r++) coastLine(g, LX[r], EDGE[r]);
    g.strokeStyle = 'rgba(' + COAST_RGB + ',' + (COAST_A * k).toFixed(3) + ')'; g.lineWidth = 1; g.stroke();
    stats.drawn = pts > 0; stats.near = K.near;
    say(stats.drawn);
    stats.ms = stats.ms * 0.9 + (performance.now() - t0) * 0.1;
  }
  function coastLine(g, L, E) {   // open runs of coast between box-edge points, each clipped at the near plane segment by segment
    var n = E.length, dz = -K.z;
    for (var i = 0; i < n; i++) {
      var j = (i + 1) % n; if (E[i] && E[j]) continue;
      var ax = L[2 * i] - K.x, ay = L[2 * i + 1] - K.y, bx = L[2 * j] - K.x, by = L[2 * j + 1] - K.y;
      var a0 = ax * K.r0 + ay * K.r1, a1 = ax * K.u0 + ay * K.u1 + dz * K.u2, a2 = ax * K.f0 + ay * K.f1 + dz * K.f2;
      var b0 = bx * K.r0 + by * K.r1, b1 = bx * K.u0 + by * K.u1 + dz * K.u2, b2 = bx * K.f0 + by * K.f1 + dz * K.f2;
      if (a2 < K.near && b2 < K.near) continue;
      if (a2 < K.near) { var t = (K.near - a2) / (b2 - a2); a0 += (b0 - a0) * t; a1 += (b1 - a1) * t; a2 = K.near; }
      else if (b2 < K.near) { var u = (K.near - b2) / (a2 - b2); b0 += (a0 - b0) * u; b1 += (a1 - b1) * u; b2 = K.near; }
      g.moveTo(K.w / 2 + a0 * K.F / a2, K.h / 2 - a1 * K.F / a2); g.lineTo(K.w / 2 + b0 * K.F / b2, K.h / 2 - b1 * K.F / b2);
    }
  }

  // land (true), sea (false) or unknown outside the coastline box (null), by the even-odd rule over every ring; ~1 km
  function isLand(lat, lon) {
    lat = +lat; lon = +lon;
    if (!(lat >= B[0] && lat <= B[2] && lon >= B[1] && lon <= B[3])) return null;
    var inside = false;
    for (var r = 0; r < RINGS.length; r++) {
      var p = RINGS[r], n = p.length / 2;
      for (var i = 0, j = n - 1; i < n; j = i++) {
        var yi = p[2 * i], xi = p[2 * i + 1], yj = p[2 * j], xj = p[2 * j + 1];
        if ((yi > lat) !== (yj > lat) && lon < (xj - xi) * (lat - yi) / (yj - yi) + xi) inside = !inside;
      }
    }
    return inside;
  }

  P.underlay('ground-land', draw);
  P.groundLand = {
    stats: function () { return JSON.parse(JSON.stringify(stats)); },
    isLand: isLand,
    on: function () { return on; },
    set: function (x) { on = !!x; if (!on) say(false); return on; }
  };
})();
