// Studio-Grade VE v9 Corner Column Architectural Proof Scene
// Demonstrates: arch_studio PBR lighting, unobstructed corner column blink & dissolve,
// localized cutaway with collision-free elevatedFlow load arrows, seismic CR/CM torsion,
// cylindrical rebarCage, bolted steelJacket (auto-framed both columns), and rigid vs sliding glazingHeadDetail.

export function build(root, node, { THREE: T, kit, frameBox }) {
  const mode = node.params?.beat ?? 'establishing';

  // Macro glazing comparison beat (side-by-side rigid vs sliding deflection-head slip joint)
  if (mode === 'glazing_macro') {
    const grp = new T.Group();
    root.add(grp);
    const topUnit = new T.Group();
    topUnit.position.set(0, 1.48, 0);
    grp.add(topUnit);
    const botUnit = new T.Group();
    botUnit.position.set(0, -1.02, 0);
    grp.add(botUnit);

    const rigid = kit.glazingHeadDetail(topUnit, { width: 2.5, glassHeight: 1.35, mode: 'rigid' });
    const sliding = kit.glazingHeadDetail(botUnit, { width: 2.5, glassHeight: 1.35, mode: 'sliding' });

    // Clean matte architectural plinth under the lower unit
    const baseMat = kit.archConcreteMaterial('#cdc5b8', 3, 1);
    const plinth = kit.chamferBox(grp, [0, -2.52, 0], [3.3, 0.22, 1.25], baseMat, 0.02);
    plinth.receiveShadow = true;

    return {
      update(value, progress, t) {
        const creep = T.MathUtils.clamp((t - 0.35) / 2.6, 0, 1);
        const eased = creep * creep * (3 - 2 * creep);
        rigid.update(eased, t);
        sliding.update(eased, t);
      },
    };
  }

  // Shared 5-story architectural building parameters
  const stories = 5;
  const storyH = 2.15;
  const spanX = 6.2;
  const spanZ = 5.4;
  const slabT = 0.24;
  const colW = 0.44;
  const bx = [-spanX / 2 + 0.35, 0, spanX / 2 - 0.35];
  const bz = [-spanZ / 2 + 0.35, 0, spanZ / 2 - 0.35];

  const bldg = new T.Group();
  root.add(bldg);

  // Studio PBR materials
  const concMat = kit.archConcreteMaterial('#cec5b7', 3, 2);
  const concSlabMat = kit.archConcreteMaterial('#d8d0c3', 4, 3);
  const concGhostMat = new T.MeshStandardMaterial({
    color: '#d8d2c7', transparent: true, opacity: 0.24, depthWrite: false, roughness: 0.7,
  });
  const darkAlum = kit.brushedSteelMaterial('#2c3540', { roughness: 0.28, metalness: 0.84 });
  const woodMat = kit.archWoodMaterial('#c9945e', 2, 2);
  const glassMat = kit.archGlassMaterial({ color: '#8fc5db', opacity: 0.38 });
  const interiorFloorMat = new T.MeshStandardMaterial({ color: '#cfc7ba', roughness: 0.85, metalness: 0.02 });
  const coreWallMat = kit.archConcreteMaterial('#cfc8bc', 2, 2);

  // Architectural plinth + deep soft contact AO shadow on floor
  const plinth = kit.chamferBox(bldg, [0, -0.14, 0], [spanX + 1.1, 0.28, spanZ + 1.1], concSlabMat, 0.03);
  plinth.receiveShadow = true;
  kit.contact(bldg, [0, -0.275, 0], [spanX + 3.2, spanZ + 3.2], 0.92);

  // Build stories
  const cornerCols = [];
  const edgeColA = []; // Front-middle column (0, z=+front)
  const edgeColB = []; // Right-middle column (x=+right, 0)
  const frontGlassPanels = [];
  const slabs = [];
  const cornerBeams = [];

  for (let s = 0; s <= stories; s++) {
    const y = s * storyH;
    const isCutawayFloor = (mode === 'load_flow' || mode === 'rebar' || mode === 'jackets') && (s === 2 || s === 3);
    const slab = kit.chamferBox(bldg, [0, y, 0], [spanX, slabT, spanZ], concSlabMat, 0.018);
    slab.castShadow = slab.receiveShadow = true;
    slabs.push({ mesh: slab, baseY: y, story: s });

    if (s === stories) {
      // Rooftop parapet + architectural timber pergola (matches master architectural reference!)
      const pH = 0.58, pT = 0.20;
      kit.chamferBox(bldg, [0, y + slabT / 2 + pH / 2, -spanZ / 2 + pT / 2], [spanX, pH, pT], concMat, 0.015);
      kit.chamferBox(bldg, [-spanX / 2 + pT / 2, y + slabT / 2 + pH / 2, 0], [pT, pH, spanZ], concMat, 0.015);
      kit.chamferBox(bldg, [0, y + slabT / 2 + pH / 2, spanZ / 2 - pT / 2], [spanX, pH, pT], concMat, 0.015);
      kit.chamferBox(bldg, [spanX / 2 - pT / 2, y + slabT / 2 + pH / 2, 0], [pT, pH, spanZ], concMat, 0.015);
      // Warm timber rooftop pergola over rear-left bay
      const py = y + slabT / 2 + 1.35;
      for (const px of [-2.4, -0.2]) {
        for (const pz of [-2.0, 0.0]) {
          kit.box(bldg, [px, y + slabT / 2 + 0.68, pz], [0.12, 1.35, 0.12], darkAlum);
        }
      }
      for (let i = 0; i < 9; i++) {
        const lx = T.MathUtils.lerp(-2.45, -0.15, i / 8);
        kit.box(bldg, [lx, py, -1.0], [0.08, 0.10, 2.25], woodMat);
      }
      continue;
    }

    const cy = y + storyH / 2;
    const colH = storyH - slabT;

    // Concrete structural core (rear-left stiffer shear core for CR eccentricity)
    const coreX = -spanX / 2 + 1.15, coreZ = -spanZ / 2 + 1.05;
    kit.chamferBox(bldg, [coreX, cy, coreZ - 0.72], [2.1, colH, 0.24], coreWallMat, 0.012);
    kit.chamferBox(bldg, [coreX - 0.96, cy, coreZ], [0.24, colH, 1.65], coreWallMat, 0.012);

    // Grid of 3x3 columns
    for (let ix = 0; ix < 3; ix++) {
      for (let iz = 0; iz < 3; iz++) {
        const cx = bx[ix], cz = bz[iz];
        const isFrontCorner = (ix === 2 && iz === 2);
        const isSetbackA = (ix === 1 && iz === 2);
        const isSetbackB = (ix === 2 && iz === 1);
        const cMat = isFrontCorner ? kit.archConcreteMaterial('#c9bfb0', 1, 2) : concMat;
        const col = kit.chamferBox(bldg, [cx, cy, cz], [colW, colH, colW], cMat, 0.016);
        col.castShadow = col.receiveShadow = true;
        if (isFrontCorner) {
          cornerCols.push({ mesh: col, baseY: cy, story: s });
          if (mode !== 'establishing') col.visible = false; // Already removed in beats 2-5!
        }
        if (isSetbackA) edgeColA.push(col);
        if (isSetbackB) edgeColB.push(col);
      }
    }

    // Perimeter beams at top of story
    const beamY = y + storyH - slabT / 2 - 0.22;
    const isRebarBeam = (mode === 'rebar' && s === 2);
    const bMat = isRebarBeam ? concGhostMat : concMat;
    // Front right cantilever beam (from setback A to free corner)
    const bmA = kit.chamferBox(bldg, [spanX / 4 - 0.12, beamY, bz[2]], [spanX / 2 - 0.2, 0.44, 0.34], bMat, 0.012);
    // Right front cantilever beam (from setback B to free corner)
    const bmB = kit.chamferBox(bldg, [bx[2], beamY, spanZ / 4 - 0.12], [0.34, 0.44, spanZ / 2 - 0.2], bMat, 0.012);
    if (isRebarBeam) cornerBeams.push(bmA, bmB);

    // Glazing & architectural louvers — keep front corner glass recessed slightly so corner column is 100% visible!
    const hideFrontCornerGlass =
      (mode === 'load_flow' && (s === 1 || s === 2)) ||
      (mode === 'rebar' && (s === 1 || s === 2)) ||
      (mode === 'jackets' && (s === 0 || s === 1 || s === 2));

    // Left-front bay glass + warm vertical wood louvers (stays intact for 75% architectural context!)
    const gH = colH - 0.08;
    const leftGlass = kit.box(bldg, [-spanX / 4, cy, spanZ / 2 - 0.18], [spanX / 2 - 0.45, gH, 0.04], glassMat);
    leftGlass.castShadow = false;
    // Mullions on left bay
    for (const mx of [-spanX / 2 + 0.35, -spanX / 4, 0]) {
      kit.box(bldg, [mx, cy, spanZ / 2 - 0.14], [0.07, gH, 0.09], darkAlum);
    }
    // Warm timber accent louvers on left edge
    for (let lv = 0; lv < 4; lv++) {
      kit.box(bldg, [-spanX / 2 + 0.62 + lv * 0.22, cy, spanZ / 2 - 0.06], [0.05, gH, 0.14], woodMat);
    }

    // Back-right bay glass
    const backRightGlass = kit.box(bldg, [spanX / 2 - 0.18, cy, -spanZ / 4], [0.04, gH, spanZ / 2 - 0.45], glassMat);
    backRightGlass.castShadow = false;
    for (const mz of [-spanZ / 2 + 0.35, -spanZ / 4, 0]) {
      kit.box(bldg, [spanX / 2 - 0.14, cy, mz], [0.09, gH, 0.07], darkAlum);
    }

    // Front-right panoramic corner glazing (recessed behind corner column so column is never hidden!)
    if (!hideFrontCornerGlass) {
      const fg1 = kit.box(bldg, [spanX / 4 - 0.16, cy, spanZ / 2 - 0.42], [spanX / 2 - 0.68, gH, 0.04], glassMat);
      const fg2 = kit.box(bldg, [spanX / 2 - 0.42, cy, spanZ / 4 - 0.16], [0.04, gH, spanZ / 2 - 0.68], glassMat);
      fg1.castShadow = fg2.castShadow = false;
      frontGlassPanels.push(fg1, fg2);
    }

    // Subtle matte interior floor slab shadow plate (gives architectural depth without toy sofas!)
    kit.box(bldg, [-0.35, y + slabT / 2 + 0.02, -0.35], [spanX - 0.9, 0.03, spanZ - 0.9], interiorFloorMat);
  }

  // Beat-specific studio elements
  const rigs = [];
  if (mode === 'establishing') {
    for (const cc of cornerCols) {
      rigs.push(kit.cornerHighlightRig(bldg, {
        size: [colW, storyH - slabT, colW],
        pos: [bx[2], cc.baseY, bz[2]],
        color: kit.focusRoles.danger,
      }));
    }
  }

  let flowA, flowB, deflectArrow, deflectSlabOverlay;
  if (mode === 'load_flow') {
    const slabTopY = 2 * storyH + slabT / 2;
    // Collision-free elevated load flows strictly ABOVE slabTopY + 0.34!
    flowA = kit.elevatedFlow(bldg, {
      points: [
        [bx[2] - 0.15, slabTopY, bz[2] - 0.15],
        [bx[2] * 0.52, slabTopY + 0.12, bz[2] - 0.10],
        [bx[1] + 0.12, slabTopY, bz[2] - 0.08],
      ],
      surfaceY: slabTopY,
      clearance: 0.36,
      color: '#f59e0b',
      tubeRadius: 0.044,
      headCount: 3,
      headScale: 0.23,
      speed: 0.55,
    });
    flowB = kit.elevatedFlow(bldg, {
      points: [
        [bx[2] - 0.15, slabTopY, bz[2] - 0.15],
        [bx[2] - 0.10, slabTopY + 0.12, bz[2] * 0.52],
        [bx[2] - 0.08, slabTopY, bz[1] + 0.12],
      ],
      surfaceY: slabTopY,
      clearance: 0.36,
      color: '#f59e0b',
      tubeRadius: 0.044,
      headCount: 3,
      headScale: 0.23,
      speed: 0.55,
    });
    // Crisp downward deflection indicator outside the free corner tip
    deflectArrow = kit.elevatedFlow(bldg, {
      points: [
        [bx[2] + 0.42, 2 * storyH + 0.65, bz[2] + 0.42],
        [bx[2] + 0.42, 2 * storyH - 0.85, bz[2] + 0.42],
      ],
      surfaceY: null,
      color: kit.focusRoles.danger,
      tubeRadius: 0.042,
      headCount: 2,
      headScale: 0.24,
      speed: 0.65,
      showStandoffs: false,
    });
    // Stress tint patch on the deflecting corner slab
    const stressMat = new T.MeshBasicMaterial({ color: '#e11d48', transparent: true, opacity: 0.0, depthWrite: false });
    deflectSlabOverlay = new T.Mesh(new T.PlaneGeometry(2.8, 2.5), stressMat);
    deflectSlabOverlay.rotation.x = -Math.PI / 2;
    deflectSlabOverlay.position.set(spanX / 4 - 0.05, slabTopY + 0.012, spanZ / 4 - 0.05);
    bldg.add(deflectSlabOverlay);
  }

  let pinCR, pinCM, twistRibbon;
  if (mode === 'torsion') {
    const roofY = stories * storyH + slabT / 2;
    pinCR = kit.floatingPin(bldg, {
      pos: [-1.85, roofY + 2.35, -1.55],
      anchor: [-1.85, roofY + 0.05, -1.55],
      color: kit.focusRoles.tension,
      scale: 0.52,
    });
    pinCM = kit.floatingPin(bldg, {
      pos: [0.35, roofY + 2.35, 0.25],
      anchor: [0.35, roofY + 0.05, 0.25],
      color: '#f59e0b',
      scale: 0.52,
    });
    twistRibbon = kit.offsetArcRibbon(bldg, {
      center: [-1.2, 0, -1.0],
      radius: 5.55,
      y: roofY + 1.05,
      startAngle: -0.45,
      endAngle: 1.55,
      width: 0.46,
      thickness: 0.10,
      color: kit.focusRoles.danger,
    });
  }

  let cageA, cageB, cageDiag;
  if (mode === 'rebar') {
    const beamY = 2 * storyH + storyH - slabT / 2 - 0.22;
    // Real cylindrical ribbed steel rebar cages inside the two cantilever edge beams + diagonal corner tie!
    cageA = kit.rebarCage(bldg, {
      length: spanX / 2 - 0.15,
      width: 0.30,
      height: 0.38,
      topBars: 4,
      bottomBars: 3,
      barRadius: 0.026,
      stirrupCount: 11,
      stirrupRadius: 0.015,
      diagonals: false,
    });
    cageA.group.position.set(spanX / 4 - 0.12, beamY, bz[2]);

    cageB = kit.rebarCage(bldg, {
      length: spanZ / 2 - 0.15,
      width: 0.30,
      height: 0.38,
      topBars: 4,
      bottomBars: 3,
      barRadius: 0.026,
      stirrupCount: 10,
      stirrupRadius: 0.015,
      diagonals: false,
    });
    cageB.group.rotation.y = Math.PI / 2;
    cageB.group.position.set(bx[2], beamY, spanZ / 4 - 0.12);

    // Diagonal backspan cantilever rebar truss anchoring free corner to interior column (0,0)
    cageDiag = kit.rebarCage(bldg, {
      length: Math.hypot(bx[2], bz[2]) - 0.3,
      width: 0.28,
      height: 0.36,
      topBars: 3,
      bottomBars: 3,
      barRadius: 0.028,
      stirrupCount: 10,
      stirrupRadius: 0.014,
      diagonals: true,
    });
    cageDiag.group.position.set(bx[2] * 0.5, beamY, bz[2] * 0.5);
    cageDiag.group.rotation.y = -Math.atan2(bz[2], bx[2]);
  }

  const jackets = [];
  if (mode === 'jackets') {
    // Bolted steel column jackets on BOTH setback edge columns (stories 0, 1, 2)
    for (const s of [0, 1, 2]) {
      const cy = s * storyH + storyH / 2;
      const colH = storyH - slabT;
      const jA = kit.steelJacket(bldg, { width: colW, depth: colW, height: colH, strapCount: 5 });
      jA.group.position.set(bx[1], cy, bz[2]);
      const jB = kit.steelJacket(bldg, { width: colW, depth: colW, height: colH, strapCount: 5 });
      jB.group.position.set(bx[2], cy, bz[1]);
      jackets.push(jA, jB);
    }
  }

  return {
    update(value, progress, t) {
      if (mode === 'establishing') {
        // Unmistakable red blink from t=0.05..1.8s, then smooth dissolve & upward retraction
        const dissolve = T.MathUtils.clamp((t - 1.8) / 1.6, 0, 1);
        const eased = dissolve * dissolve * (3 - 2 * dissolve);
        cornerCols.forEach((cc, idx) => {
          const mat = cc.mesh.material;
          if (dissolve < 0.99) {
            cc.mesh.visible = true;
            cc.mesh.scale.set(1 - eased * 0.25, 1, 1 - eased * 0.25);
            cc.mesh.position.y = cc.baseY + eased * 0.35;
            mat.transparent = dissolve > 0.01;
            mat.opacity = 1 - eased;
            const wave = 0.5 + 0.5 * Math.sin(t * 3.4 * Math.PI * 2);
            mat.emissive.set(kit.focusRoles.danger);
            mat.emissiveIntensity = (1 - eased * 0.5) * (0.28 + 0.62 * wave);
          } else {
            cc.mesh.visible = false;
          }
          rigs[idx].update(1 - eased * 0.72, t, 3.4);
        });
      } else if (mode === 'load_flow') {
        const p = T.MathUtils.clamp(t / 1.8, 0, 1);
        flowA.update(p, t);
        flowB.update(p, t);
        deflectArrow.update(T.MathUtils.clamp((t - 0.2) / 1.2, 0, 1), t);
        // Subtle elastic corner deflection wave on story 2 slab
        const sag = 0.035 * Math.sin(Math.min(1, t / 2.2) * Math.PI * 0.5) * (0.85 + 0.15 * Math.sin(t * 3.2));
        slabs[2].mesh.rotation.z = -sag;
        slabs[2].mesh.rotation.x = sag;
        deflectSlabOverlay.material.opacity = 0.12 + 0.16 * (0.5 + 0.5 * Math.sin(t * 3.8));
        // Highlight both setback edge columns receiving the load
        const wave = 0.5 + 0.5 * Math.sin(t * 2.8 * Math.PI * 2);
        [edgeColA[1], edgeColA[2], edgeColB[1], edgeColB[2]].forEach(c => {
          if (!c) return;
          c.material.emissive.set('#f59e0b');
          c.material.emissiveIntensity = 0.15 + 0.28 * wave;
        });
      } else if (mode === 'torsion') {
        // Elastic seismic torsional twist around stiffer rear-left core
        const amp = Math.min(1, t / 0.8) * 0.085;
        bldg.rotation.y = Math.sin(t * 2.4) * amp;
        pinCR.update(t);
        pinCM.update(t);
        twistRibbon.update(T.MathUtils.clamp(t / 1.5, 0, 1), t);
      } else if (mode === 'rebar') {
        const p = T.MathUtils.clamp(t / 2.0, 0, 1);
        cageA.update(p, t, '#f59e0b', 0.55);
        cageB.update(p, t, '#f59e0b', 0.55);
        cageDiag.update(T.MathUtils.clamp((t - 0.4) / 1.8, 0, 1), t, '#0ea5e9', 0.55);
      } else if (mode === 'jackets') {
        const p = T.MathUtils.clamp(t / 1.9, 0, 1);
        jackets.forEach(j => j.update(p, t, '#0284c7', 0.65));
      }
    },
  };
}
