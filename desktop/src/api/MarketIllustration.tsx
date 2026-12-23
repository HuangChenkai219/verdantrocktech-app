import type {Country} from './lead-routes'

// All four ink drawings share a 174 × 80 canvas and a waterfront at y=66.
// Use the card's own paper colour to separate overlapping silhouettes in both themes.
function Waterfront({sun,cloud,birds}:{sun:number;cloud:number;birds:number}){
  return <>
    <circle cx={sun} cy="35" r="26" fill="currentColor" stroke="none" opacity=".085"/>
    <g className="mc-detail">
      <path transform={`translate(${cloud} 0)`} opacity=".56"
        d="M0 24h6c.6-3.4 3.4-5.2 6.9-4.3a6.6 6.6 0 0 1 12.7 1H31m-27 6h12m5-3h15"/>
      <path transform={`translate(${birds} 0)`}
        d="M0 12q3.2-.5 5 2.2 1.1-3.3 5-3.8M12 17q2.2-.2 3.4 1.6 1.1-2.3 3.5-2.5"/>
    </g>
  </>
}

function Guangzhou(){
  return <>
    <Waterfront sun={101} cloud={6} birds={136}/>
    <path className="mc-far" d="M4 66V51h8v-7h8v9h13V36h12v12h12v-8h6v-6h7v20h10v12Zm86 0V50h9V39h8V28h9v18h12V35h9v10h12v9h9v-6h9v18Z"/>
    {/* Pearl River New Town. Recessed rooflines and the curved IFC facade. */}
    <path className="mc-paper" d="M14 65V46h3V34h8v12h4v19m5 0V28l6-3 7 4v36m5 0V24l4-4v-4h8v11h3v38m36 0V41h11v24m5 0q-2-28 2-45l9 3q3 12 1 42m6 0V37l10-7v35m4 0V48h9v17"/>
    <path className="mc-wash" d="M40 25l7 4v34h-7ZM60 16h4v11h3v36h-7Zm66 6 4 1q3 12 1 42h-5Zm17 11 4-3v34h-4Z"/>
    <path className="mc-detail" d="M20 38v13m2-13v9m15-17v21m3-25v24m4-19v19m12-28v33m4-36v40m4-30v26m-11-23h13m-13 10h13m40 3h5m-5 4h5m-5 4h5m12-29q-2 13-1 30m4-31q1 10 1 29m-8-18 12 1m-12 7 12 1m9-5v17m4-20v22m10-6v7"/>
    {/* Canton Tower, including the lattice, observation decks and mast. */}
    <path className="mc-stroke mc-paper" d="M74 65Q88 38 77 20h17q-10 19 3.5 45Z"/>
    <path className="mc-wash" d="M94 20q-10 19 3.5 45H87q-3-29 7-45Z"/>
    <path className="mc-detail" d="M78 21q5 25 19 44m-15-44q2 18 10 44m-5-44q-2 19 0 44m6-44Q87 48 75 65m14-44Q89 39 81 65m-1-38 11 1m-10 6 9 1m-9 6 9 1m-10 6 11 1m-13 6 15 1m-17 5 19 1"/>
    <path className="mc-paper" d="M75 18h21l-2 3H77Zm5-3h11v3H80Z"/>
    <path d="M85.5 15V2m-1.5 13V9h3v6"/>
    {/* The road crosses in front of the skyline. */}
    <path className="mc-paper" d="M4 66v-6q39-6 72 2h24q36-6 70-1v5"/>
    <path className="mc-stroke" d="M12 60q21-26 50 0m42 2q24-23 53-2"/>
    <path className="mc-detail" d="M18 54v4m6-8v8m6-10v9m7-10v10m7-9v9m7-5v6m6-3v4m56-3v4m7-7v6m7-9v9m7-9v9m7-7v7m7-4v4M5 63q36-6 69 2m29 0q36-6 66-1M20 61v4m35-4v4m63-3v3m31-3v3"/>
  </>
}

function Singapore(){
  return <>
    <Waterfront sun={112} cloud={7} birds={41}/>
    <path className="mc-far" d="M4 66V49h6V36h8v11h15V33h19v17h8v16Zm65 0V53h9v-9h9v22Zm23 0V48h7v-5h7v23Zm21 0V50h11v-8h7v16h16v-5h12v-8h7v21Z"/>
    <path className="mc-paper" d="M7 65V54h7V41h8v24m3 0V29l5-3 5 3v36m3 0V37h3v-4h6v4h2v28"/>
    <path className="mc-wash" d="M30 26l5 3v36h-5Zm14 8h3v3h2v26h-5Z"/>
    <path className="mc-detail" d="M17 44v12m3-12v12m8-25v18m3-19v18m-1-22v-4m11 18h5m-5 4h5m-5 4h5m-5 4h5"/>
    {/* Flyer. A fine outer rim and individual capsules keep the wheel light. */}
    <g transform="translate(149 34)">
      <circle r="16.4"/><circle className="mc-detail" r="14.8"/>
      {Array.from({length:12},(_,i)=><g key={i} transform={`rotate(${30*i})`}>
        <path className="mc-detail" d="M0 0V-15"/>
        <path strokeWidth="1.8" d="M-1-16.5h2"/>
      </g>)}
      <path d="M-9 31 0 0l9 31m-12-9h7"/><circle className="mc-paper" r="1.9"/>
    </g>
    {/* Three tapered hotel towers and the SkyPark's overhanging hull. */}
    {[0,21,42].map((x,i)=><g key={x} transform={`translate(${58+x} ${-i})`}>
      <path className="mc-paper" d={`M6 27h12q-5 18-3 ${38+i}H-2Q4 46 6 27Z`}/>
      <path className="mc-wash" d={`M13 27h5q-5 18-3 ${38+i}H9q-1-22 4-${38+i}Z`}/>
      <path className="mc-detail" d="M9 28Q7 46 3 62m10-34Q9 44 9 63m-4-28h10M4 43h10M2 51h12M0 59h14"/>
    </g>)}
    <path className="mc-stroke mc-paper" d="M49 23Q86 16 131.5 17l-5 5Q112 28 56 27Z"/>
    <path className="mc-detail" d="M53 24.5q35-5 74-4.5m-64 1v-2h10m8-1v-3h14v2m21 0v-5m3 5v-3m-43 4 2-2m19 1 3-3h5l2 2"/>
    <path className="mc-wash" d="M53 24q33-4 75-4-12 7-72 7Z"/>
    {/* Lotus petals at the waterline, low glass pavilions and quay. */}
    <path className="mc-paper" d="M12 66q2-9 13-9t13 9m4 0q2-7 10-7t10 7m4 0v-5l25-4 8 4v5"/>
    <path className="mc-detail" d="M17 64q3-6 8-7m1 0q5 2 7 7m15 0 4-5m0 0 5 5m13-1 21-3 5 3"/>
    <path className="mc-paper" d="M118 64q-12-5-14-14l11 4-2-10q8 2 12 11l7-9-1 8 11-5q-5 12-17 15v2h-7Z"/>
    <path className="mc-detail" d="M115 54q2 5 6 8l-8-18m12 11-2 7m8-8-6 8m-18-10 11 10"/>
  </>
}

function TwinTower({x}:{x:number}){
  return <g transform={`translate(${x} 0)`}>
    <path className="mc-stroke mc-paper" d="M-11 65V46l2-3V32l2-2V21l2-2v-4l3-4V8h4v3l3 4v4l2 2v9l2 2v11l2 3v19Z"/>
    <path className="mc-wash" d="M2 11l3 4v4l2 2v9l2 2v11l2 3v19H4Z"/>
    <path d="M0 8V1.7m-5 16h10m-12 5h14m-16 10h18m-20 14h22"/>
    <path className="mc-detail" d="M-2.5 15-4 62m6.5-47L4 62m-11-29-1 29m15-29 1 29m-12.5-46h9m-11 10h13m-13 3h13m-15 7h17m-17 3.5h17m-17 3.5h17M-11 50h22m-22 4h22m-22 4h22m-22 4h22"/>
  </g>
}

function KualaLumpur(){
  return <>
    <Waterfront sun={88} cloud={132} birds={14}/>
    <path className="mc-far" d="M4 66V49h10V36h8v15h10V37h12v10h7V34h12v32Zm65 0V40h6v-8h11v14h6v20Zm35 0V50h9V35h7v7h8v-9h10v16h12v-9h7v10h11v16Z"/>
    {/* Menara KL and the folded planes of Merdeka 118. */}
    <path className="mc-paper" d="M9 66V46h9v19m3 0V42l6-5v28m5-2 3-32-4-4v-5h3l2-3h3l2 3h3v5l-4 4 3 32Zm13 1V39h6v25m69 0V43h7v21m4 0V37l5-7v-5l9-8v47m5 0V41l7 4v19"/>
    <path className="mc-wash" d="M37.5 31H40l3 32h-5.5ZM131 37l14 15V17l-9 13Z"/>
    <path className="mc-detail" d="M13 49v10m24.5-40V8m-1.5 9h3m-8 8h13m-13 2h13m-10 3h7m-3 4v21m94-17 13 14m-9-22 9 7-8 22m8-42V8m-6 18 6-5m8 25v10"/>
    <TwinTower x={66}/><TwinTower x={107}/>
    <path className="mc-paper" d="M75 36h23v4H75Zm0 16 9-12h5l9 12m-23-5 7-7m16 7-7-7"/>
    <path className="mc-detail" d="M76 38h21m-18-1v2m4-2v2m4-2v2m4-2v2m4-2v2"/>
    {/* The low concert hall roof and the trees in KLCC Park. */}
    <path className="mc-paper" d="M4 66v-3q1-5 7-4 3-7 10-3 6-2 8 5 3-2 7 1 3-8 10-5 7-5 11 2 5 0 7 7m0 0v-5l9-4h27l9 4v5m0 0q1-7 7-6 3-6 8-4 6-7 12 1 4-2 7 3 8-8 14-1 8-4 12 7"/>
    <path className="mc-detail" d="M10 63q3-5 8-4m23 3q4-4 8-2m18 1h39M72 62v3m6-3v3m6-3v3m6-3v3m6-3v3m6-3v3m22-5q4-5 10-1m15 3q3-3 6 0"/>
  </>
}

function HoChiMinhCity(){
  return <>
    <Waterfront sun={85} cloud={7} birds={103}/>
    <path className="mc-far" d="M4 66V48h8V37h9v11h11v-5h12V31h8v17h12v-5h10v7h7V33h6v-6h5v24h8V37h11v9h10v-9h11v-7h10v20h11V38h8v10h6v18Z"/>
    {/* Bitexco Financial Tower with its helipad, and Landmark 81. */}
    <path className="mc-paper" strokeOpacity=".76" d="M7 65V53h8v12M19 65V40h8v25M33 65q-6-25 2-44 13 6 9 44ZM49 65V42h7v23M78 65V49h10v16M93 65V39l8-4v30M115 65V45h5v20M122 65V33h4v-9h4v-9h5V9h4v14h4v10h4v32M153 65V43h9v22"/>
    <path className="mc-wash" d="M35 21q13 6 9 44h-5q2-26-4-44Zm91 4h3v37h-3Zm10-15h3v13h4v10h4v31h-11Z"/>
    <path className="mc-detail" d="M22 44v10M35 22q4 9 2 32M32 31l11-2M31 37l13-2M32 43l12-2M97 40v10M126 35v19M130 26v28M134 17v37M137 9V2M139 23v31M143 33v21M127 29h8M123 39h12M139 37h7M131 21h8M155 47h5m-5 4h5"/>
    <path className="mc-paper" d="m36 35 14-4q1 3-3 4l-10 2Z"/>
    <path className="mc-paper" d="M4 66V55h165v11"/>
    {/* The opposing cable fans meet at the centre of the Phu My span. */}
    <path className="mc-detail" d="M11 56 64 21 87 56M20 56l44-31 18 31M29 56l35-27 14 27M38 56l26-23 10 23M47 56l17-19 7 19M87 56l23-35 53 35M92 56l18-31 44 31M96 56l14-27 35 27m-45 0 10-23 26 23m-33 0 7-19 17 19"/>
    <path className="mc-stroke mc-paper" d="M59 58l4-39h2l4 39H66l-2-19-2 19Zm46 0 4-39h2l4 39h-3l-2-19-2 19Z"/>
    <path className="mc-paper" d="M4 55h165v3H4Zm54 3h12l-3 3v5h-6v-5Zm46 0h12l-3 3v5h-6v-5ZM17 58h4v8h-4Zm136 0h4v8h-4Z"/>
    <path className="mc-detail" d="M61 61h6m40 0h6M24 64h16l-2 2H26Zm4 0 2-3h4l3 3m95-1h13"/>
  </>
}

const scenes={cn:Guangzhou,sg:Singapore,my:KualaLumpur,vn:HoChiMinhCity}

export function MarketIllustration({country}:{country:Country}){
  const Scene=scenes[country]
  return <svg className="mc-art" viewBox="0 0 174 80" fill="none" stroke="currentColor" strokeWidth="1.05"
    strokeLinejoin="round" strokeLinecap="round" aria-hidden="true" focusable="false">
    <Scene/>
    <path d="M3 66h167"/>
    <path className="mc-detail" d="M9 69h18m4 1h8m4-1h20m7 1h34m8-1h13m8 1h23m4-1h6M23 73h11m11 0h9m7-1h12m5 2h17m6-2h8m9 1h22M64 76h9m24 0h10"/>
  </svg>
}
