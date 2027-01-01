-- Vehicles of the traffic, in metres. share: how many of them. pull: how hard they accelerate, m/s². pace: how fast they like to go compared with the road.
return {
  {id = 'hatch', length = 3.95, width = 1.70, axles = 2.49, nose = .78, share = 34},
  {id = 'sedan', length = 4.45, width = 1.74, axles = 2.60, nose = .85, share = 20},
  {id = 'suv', length = 4.35, width = 1.82, axles = 2.62, nose = .84, share = 18},
  {id = 'pickup', length = 4.50, width = 1.75, axles = 2.74, nose = .85, share = 8},
  {id = 'van', length = 4.90, width = 1.95, axles = 3.00, nose = .90, share = 5, pull = 1.3},
  {id = 'truck', length = 7.20, width = 2.25, axles = 4.20, nose = 1.15, share = 4, pull = 1.0, pace = .9},
  {id = 'sjc_azul', length = 12.2, width = 2.55, axles = 6.0, nose = 2.7, share = 2, pull = 1.0, pace = .85},
}
