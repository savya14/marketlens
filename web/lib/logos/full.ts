import aapl from "./full/AAPL.svg";
import abbv from "./full/ABBV.svg";
import amd from "./full/AMD.svg";
import amzn from "./full/AMZN.svg";
import avgo from "./full/AVGO.svg";
import bac from "./full/BAC.svg";
import brkb from "./full/BRK-B.svg";
import cat from "./full/CAT.svg";
import cop from "./full/COP.svg";
import cost from "./full/COST.svg";
import csco from "./full/CSCO.svg";
import cvx from "./full/CVX.svg";
import de from "./full/DE.webp";
import etn from "./full/ETN.svg";
import ge from "./full/GE.svg";
import googl from "./full/GOOGL.svg";
import gs from "./full/GS.svg";
import hd from "./full/HD.svg";
import intc from "./full/INTC.svg";
import jnj from "./full/JNJ.svg";
import jpm from "./full/JPM.svg";
import ko from "./full/KO.svg";
import lin from "./full/LIN.webp";
import lly from "./full/LLY.svg";
import lrcx from "./full/LRCX.svg";
import ma from "./full/MA.svg";
import mcd from "./full/MCD.svg";
import meta from "./full/META.svg";
import mpc from "./full/MPC.svg";
import mrk from "./full/MRK.svg";
import ms from "./full/MS.webp";
import msft from "./full/MSFT.svg";
import mu from "./full/MU.svg";
import nee from "./full/NEE.svg";
import nem from "./full/NEM.webp";
import nflx from "./full/NFLX.svg";
import nvda from "./full/NVDA.svg";
import pg from "./full/PG.svg";
import pltr from "./full/PLTR.svg";
import pm from "./full/PM.svg";
import rtx from "./full/RTX.svg";
import so from "./full/SO.svg";
import tjx from "./full/TJX.svg";
import tmo from "./full/TMO.svg";
import tsla from "./full/TSLA.svg";
import unh from "./full/UNH.svg";
import v from "./full/V.svg";
import vz from "./full/VZ.svg";
import well from "./full/WELL.svg";
import wmt from "./full/WMT.svg";

/** Each whole logo without empty space around it: where its file is, and how many times wider than high it is. */
export const FULL_LOGOS: Readonly<Record<string, { src: string; ratio: number }>> = {
  AAPL: { src: aapl.src, ratio: 0.814 },
  ABBV: { src: abbv.src, ratio: 5.538 },
  AMD: { src: amd.src, ratio: 4.188 },
  AMZN: { src: amzn.src, ratio: 2.985 },
  AVGO: { src: avgo.src, ratio: 7.330 },
  BAC: { src: bac.src, ratio: 9.988 },
  "BRK-B": { src: brkb.src, ratio: 13.115 },
  CAT: { src: cat.src, ratio: 6.110 },
  COP: { src: cop.src, ratio: 4.444 },
  COST: { src: cost.src, ratio: 3.607 },
  CSCO: { src: csco.src, ratio: 1.896 },
  CVX: { src: cvx.src, ratio: 0.896 },
  DE: { src: de.src, ratio: 7.273 },
  ETN: { src: etn.src, ratio: 3.108 },
  GE: { src: ge.src, ratio: 4.244 },
  GOOGL: { src: googl.src, ratio: 4.132 },
  GS: { src: gs.src, ratio: 2.387 },
  HD: { src: hd.src, ratio: 0.999 },
  INTC: { src: intc.src, ratio: 2.576 },
  JNJ: { src: jnj.src, ratio: 10.738 },
  JPM: { src: jpm.src, ratio: 7.048 },
  KO: { src: ko.src, ratio: 6.222 },
  LIN: { src: lin.src, ratio: 2.000 },
  LLY: { src: lly.src, ratio: 1.835 },
  LRCX: { src: lrcx.src, ratio: 2.963 },
  MA: { src: ma.src, ratio: 1.618 },
  MCD: { src: mcd.src, ratio: 0.720 },
  META: { src: meta.src, ratio: 4.969 },
  MPC: { src: mpc.src, ratio: 1.248 },
  MRK: { src: mrk.src, ratio: 3.416 },
  MS: { src: ms.src, ratio: 6.957 },
  MSFT: { src: msft.src, ratio: 4.692 },
  MU: { src: mu.src, ratio: 4.665 },
  NEE: { src: nee.src, ratio: 2.287 },
  NEM: { src: nem.src, ratio: 6.667 },
  NFLX: { src: nflx.src, ratio: 3.687 },
  NVDA: { src: nvda.src, ratio: 5.409 },
  PG: { src: pg.src, ratio: 1.000 },
  PLTR: { src: pltr.src, ratio: 4.122 },
  PM: { src: pm.src, ratio: 3.801 },
  RTX: { src: rtx.src, ratio: 2.614 },
  SO: { src: so.src, ratio: 7.049 },
  TJX: { src: tjx.src, ratio: 1.704 },
  TMO: { src: tmo.src, ratio: 4.670 },
  TSLA: { src: tsla.src, ratio: 0.773 },
  UNH: { src: unh.src, ratio: 13.624 },
  V: { src: v.src, ratio: 3.079 },
  VZ: { src: vz.src, ratio: 4.457 },
  WELL: { src: well.src, ratio: 1.427 },
  WMT: { src: wmt.src, ratio: 5.263 },
};
