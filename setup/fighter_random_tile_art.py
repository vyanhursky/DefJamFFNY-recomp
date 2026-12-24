"""Original ImageGen Random thumbnail packaged as a DXT5 raster.

The image contains a cream stencil question mark on dark weathered concrete.
The native UI samples the first 74 by 92 pixels of its 128 by 128 texture.
"""
import base64
import zlib


def pixels():
    return zlib.decompress(base64.b85decode(_DXT5))


_DXT5 = (
    b'c-rk+|4$p|8Mn`E1@<7yq-y<PYK}{@y|oj3&P2r}O~6!>=2lvOl@3VT0M)95Z4IKDl9DF58f{9kCZe^`en{J#P1Be&*mNPqF~nb>'
    b'mC{6PX%}l-QwQ5L%r(LxUrH>4@Af*~-ShTOnCBC}eDuD4dG9{Y^Lf6!uPlH2Sepc7HU~Zbg>q*bPlxGM1s2BX<*|TI!Bu#^Pqe#W'
    b'Ji*>NyC|vH7Djwn6cx;H5wvNGS^a&2jUdDy6UcGO<Qr5lh4F|xCzIoLL){()H&~r?j}*|W^DRz#i=j*d^AjjMor=SF1j!zQI)A1U'
    b'?<aJxPQj0LM^N^_p63+o>eO;cS!dG7q5L)cH?vQpY2V%4sL_1%+iUnwqdx!JSb1M9C(r>zt9(QdPiNyat@2eX&>I<jnaaN{!6uXb'
    b'KdHaB3GA5P?N+eq{V?0o5`9>~gE1#+X_3|Sc13v_W21uCF9>*iPTkMXqXjIh|8ITf{(KG0zrUV}_eUcb?`b6Yj=NJ?(%v*w#ZCp!'
    b'cP3EXggmO?p{59WUCOHS=l5wj-*%Hh;s3E-ji$A=xwTmNr#L6_2c$XpUQRkF^6I!9f1k-6JIpF>i=bRKyGGa#60l+@xOs&~=l-ap'
    b'6udR_>B;Q}dsO>s&g^xJYTs1-v3KQ4Y?u422;)m1x42xy??<MFMbWNcOQ!mh4{Fl~Vf-aqhkK`A!Ta7S*u!(rllpPpZZLp;Bv@*r'
    b'h64U6%j;_|s)F;-Ns5y%pWdYK|9d<3|K{T5zY6PVXu@k!a2M9|)%oc~7*DW|J1#v0`W`{8N93S_-&zsSiJFRXz_U|s@p=&Wyb_ZS'
    b'eXiQqt1Gu|oR%+{VgCAsyI%}>V0`_;zj9Ir_}xGIWvvmxdeyUi>3|#T;op5<&~6&$JJHc@hiYG!-s0(eK6+Qd{Wi){vlO_d@^4F^'
    b'5nnI}{3p;lxh1CX-`|A&zq!4=c=;DlT^Znp`}&@~MDp*Q+%f@r+(EZQYihuMFP*G%^8(4wfP-HEKF4BvhD`&&_mvxFUvLrd)=V(B'
    b'=mTt7$OK*>#&6v?FtOCFu7~aEfY+TS*U!JWyIS2(=4XzHn}ofr@bvRN9UbcXag@c)@Re#lfc<|ZC*(lylB{!d$*l12>csxv+T2{M'
    b'{M)g=PXxtU1wYWG<>dW~aj=I7D-rQ=|13|}oI6(od>@bM2XANr4@O7JkQ?|}z9H2GCjkpcqscxCd?i>7J=X$!Qyku%ipN)+cz)=F'
    b'g1?b&#e$*0+c19Xh9suiNqadg59Yx>6KqEZ@L$mTI<HZUCl7QtSf$)@E98F+x5G5)A^C5_PqFgfW#j300)j~T|MzwZZi0U#NJsa8'
    b'KXp7(Qv?40*2>b9sJH)!)bAJMRj-22V*jqIn^g7TL!7TYiyv}*W1Y_o@uz|F2Y0Pgu;HBudiT_ZAHaI%PbR#<Dd2Z3HniAs4fZoS'
    b'r7=A20UTjFdV70R{@b*iN6kLJ#qs3oD%3w(i_SEBUg5v1skr$s#B)>mI+2L~wcXRl!jSKW*_@Q-!N0Np*MR@Oy0UAw^7MHI`1$^V'
    b'L+98<`e&WIs`7h0nqW!(8EXWYjZiPXgyXT1a`>R0h@gizY}laStJ19-d-~M$6Ypo&tb3X7f%q^xr8gMAQSdJ^5%yq5PanLWmP2Kg'
    b'YQ5@eYp}Lw-Gu!y+~IlMiT@Y=r*XYA@np4{FFn;)W&O1{%|pJg<*u(CODXtPOh7d)EiLf91w;|JP|xuMz8%B*PT<N<w3cTHjO%qa'
    b'PEjt<Bg!)BGtVmc?UgWl;#`G}u&3CgxywGl`=jkcVl~*~VDvSQQ4jtfW_!r^kNMB!Qsnzv*BK0IJuuzLSfi`mS%v@3V&}gT*UJLv'
    b';ZuE-MME8Wf#hG%YzvV7lTHf)=tBf`BwcQ@{&qM9Xut_X=_u&WShbcUB_@e_47t2w82F2@(V7RfpeM^W?s$C{AYZr=(|>UFBjEqT'
    b'sMqCD>-ll1IrELQ8d85Rh1rgtgU`eJR9THwr5XXAvfJB26^0zxgVmN3gdv6h`9lAvy|rlhFVx3(4&50d`XlV@QvN2vzr{}YhrN@s'
    b'<i;*U!Cw=sly#4g>xsSr1~6rrbj3#?|4y>0y{Wwleprs6=!w%%KV~vh=Xr()em{!^cMna1KOc{FOHzu=_q_M==OI2sSbi_?{nM^6'
    b'yOsz0c6C-+_4?p;LjP?S?>+Yl@ZV+Az42zb!oRK$*ME(zMO^<!kgs|zPSnTT;=q7f?|p^s;qpxG5b3XIn~{O}nEx-csz1Mk>%~ye'
    b'WCFeuh!4B{z_$~%oY+*M;3wqD3&U=R|KlrT(PO-;9q=<F8l$Tm@cM;5mv|HE0UU3_Ju2V7>aF6|<lo6q-&9#c+l;DSx%OF`wwsKL'
    b'V9!-ncXmtw{yW<oliTYQ{-^g9xBff#CD7cxm4jq|3`t%unV*F_ZVN<yh?tH2I&ywIl|n@R#>(krlI+L(Lt+_O&s9`xsUZA2I-qyF'
    b'1Nb*1T|I#^i2tMG!@@B;@Qv$1g730JPIUJ$__w`{vQ+!Fn8ClTw!e%)ge&O3!MME+^q{Lv_8D}58*H1agA)q>8?pblHx_aI->K!Y'
    b'>9`*1;{<!bW73hh?{+Q)-&1Spx7(p#gyZ?PZOk_Cf65Y$rxwY6i!m+|{lW;^Qt@B~==H0a*qt+Hfd8$TTtLdf_{&|IaJ`zpp?;pe'
    b'o6qN=e#G^ho$O~YoOzRZC)9V=rffW^+D})Z{-cb3I1lP-njZanhKP68GPF5J>VI=%bJ6zy3i+Kz$oWC<8P2h8bvNj{){@F*Gh{x%'
    b'%aZ(^`fWhe1Ewtf&rm#>-}}>Wo^VwX=nDJ*UcVrEy*o&In3I++0^ZbK-%(#r<`+7hRttKA`SexlAs=D5K<>RMvcIL#xRd1m5tCH&'
    b'SzWi5vtJ(6llBwL$>R$D4Mm>+zk%(2&3|f+&`<84pZi7de}=o47I`xNUlkd`-?W@B#Ly5was4bqhow+Y&%O6UqF)nXN&d%I4DSz!'
    b';&ssX<57=CQ1i>HD?_&Wy?eXC9-U~|0QtpCQ-d|Mow-f!S8}()e7wJ8|LP){udc%h47q<Q91fFuH;Lnc!oR)9`ERf#Y8j6azGr6@'
    b'C!eaGB=pfXiI9tok6YGx5!egP7s|x<f&VHi6O=Qcw@KD5$}f`stFh}LpX54dL3GbSJmG1*hdKv*MbM8u1FGKJu^v_HJqGeTr!SBU'
    b'68>wQzB$a0@y#KM>id4&##rZ0Ixa)MyUTX;Zw@=jzrfb|75+bNE5!fe&Hp=_616)5c9kz(Z-O=bSq{PXX|M{PKCbpxW^lY1%ZDUV'
    b'4+aL|enkWJKRsX1kp8wTh&iawc{*QFUJm+h>u=F$RQ<Rso#}4TAXRVvF8!hRa5y{->xEf^4)V1Jx)|#}LUkdMPg%+>tM@y)`fc)S'
    b'Lu&o{RU5<Il=|X;8?1KEzC7@+<^1^V)cYT8#qIxEt3dNPH5_6+aMJpD=%>tJ|8>19-v(U81zjja=F`;!DV{t(paXE8T8RJ4ende('
    b'hNsKRf&apJ@X+8~4zMp~^vH)GUX&dQhc80^&c@S}Zg>d%Il=0K@&({i%L#$SZs4D?=<<ega@;=$=UD~&>6^cB6#C(b+E8`>d+Pa5'
    b'k@Fv61sVl|dbrQwM4q!3Jis@@<xfm*h5DM}?s?(9&tu&U)}`F^G#O8WMusBu^IRIv=L_ct<>eLMsppRzm`K9-SZvmqei`ZoTYvr2'
    b'f4vCtK|n5#!vy}CWY75=JD`8XaNVAC9QdWUa^I4V^!I}~u&*w>KRz7KLO&#4%ewuW)%?$j`EPA6TK$jL3dlF_9V5?!aQSQ^`QMse'
    b'z6a-}5yVUKQSv?=@0CxH@j$N+r^x<*1_ibe`9Dkg|M<$4*g*QoE8zd1#r(lDME`d2<kOd)jzfJR(54|BL)Ir|Pn}4{t6VnsOR(1l'
    b'tL)L26Y;@%)Whc>KTNPkUe6u{J#->XI<5Bq3)MqoV-fRTFR)qP$R*%kK$T{bhq(X6PK~SXbN@bFzc4Ql_lHm@A2O5u0N&?ulm0Ky'
    b'q>~WeJLvK}oc~xdIRBFY<M@Ds1>okDFiVaX^37p`gChD7oVZiUl6+=&1~TORPO~`_Q}v<EiPo}UzgX{ReL$Qf?mMD*YQV1WA7+bN'
    b'|HHLBoeVq7@c#TG27^Pbj}rBT`x<D9j1TF`$}?pD*z7}Pz(3CKjXnpV2iABz{R;S3gzX!dS|f2N1pQ=;k^6}!z2tq<Gr=;3>{sZv'
    b'Qxw^+Sxdzw@_u4E-J2x$%gjwYO5ATm%c-@^B>u^2UIaaKqE-28pTd8<R-<WdFFyWDxP(i%giE-DOSptfxP(i%giE-DOSptfxVZ6u'
    b'02M+Oc>'
)
