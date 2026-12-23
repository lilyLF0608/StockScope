export interface MarketAnalysis {
  stock_code?: string
  as_of?: string
  status?: string
  data_quality?: { status: string }
  market_data?: { rows: number; latest_close: number; latest_datetime?: string; recent_returns_pct?: Record<string, number | null>; adjustment?: string; source?: string }
  technical_indicators?: Record<string, number | null>
  kit_prediction?: { status: string }
}

export interface FinalAnalysisReport {
  cached?: boolean
  schema_version: string
  stock_code: string
  company_name: string
  as_of: string
  generated_at: string
  markdown?: string
  status: string
  input_snapshot_hash: string
  input_snapshot: { text_summary: { text_count: number; sentiment_mean: number | null; bullish_share: number | null; bearish_share: number | null; event_counts: Record<string, number>; status: string }; market_analysis: MarketAnalysis; market_environment?: { status: string; indexes: Array<{ symbol: string; name: string; latest_close: number | null; return_pct: number | null; trade_date: string | null; source: string | null; status: string }> }; text_quality?: { excluded?: Record<string, number>; sources?: Record<string, { status: string }> }; text_items: Array<{ evidence_id: string; title: string; source: string; published_at: string; fetched_at: string; direction: string; event_categories: string[]; url: string }> }
  roles: Record<'bull' | 'bear' | 'chief', { status: string; model?: string; content?: { outlook: string; claims: Array<{ text: string; refs: string[] }>; risks: Array<{ text: string; refs: string[] }>; comparison?: Array<{ text: string; refs: string[] }> }; reason?: string }>
  signals: {
    consistency: string
    text_sentiment: { direction: string; value: number | null }
    technical: { direction: string }
    market_environment?: { direction: string; mean_index_return_pct: number | null; available_index_count: number; reference_only: boolean; causal_relationship_established: boolean }
    kit: { status: string }
    decision_fusion?: { direction: string; score: number | null; conflict: string; components: Array<{ name: string; score: number; weight: number }>; weights: Record<string, number>; formula: string; data_quality: string }
    control_signal?: { status?: string; direction?: string; median_return_20?: number | null; q05_return_20?: number | null; q95_return_20?: number | null; path_up_fraction?: number | null; path_fraction_interpretation?: string; usage_type?: string; is_live_forecast?: boolean; formula?: string }
  }
  limits: string[]
}

export interface AnalysisWatchItem {
  symbol: string
  exchange: string
  name: string
  kind: 'stock' | 'index'
  code?: string
}

export type KitPredictionUsage = 'historical_replay' | 'retrospective_evaluation'

export interface KitPredictionDay {
  date: string
  open: number
  high: number
  low: number
  close: number
  volume: number
}

export interface KitPredictionRecord {
  stock_code: string
  stock_name: string
  anchor_date: string
  input_start_date: string
  input_end_date: string
  forecast_start_date: string
  forecast_end_date: string
  model_name: string
  model_commit: string
  checkpoint_hash: string
  inference_generated_at: string
  inference_device: string
  inference_precision: string
  prediction_id: string
  anchor_close: number
  path_count: number
  forecast_steps: number
  predicted_ohlcv: Array<{ path_index: number; daily: KitPredictionDay[] }>
  median_path: KitPredictionDay[]
  q05_path: KitPredictionDay[]
  q95_path: KitPredictionDay[]
  actual_return: Record<string, number> | null
  actual_ohlcv?: KitPredictionDay[] | null
  actual_data_provenance?: { source: string; adjustment: string; sha256: string } | null
  price_adjustment: string | null
  path_direction_fraction: { up: number; down: number; flat: number; interpretation: string }
  provenance_status: string
  usage_type: KitPredictionUsage
  availability_note: string
  raw_paths_sha256: string
}

export interface KitPredictionIndexItem extends Omit<KitPredictionRecord,
  'predicted_ohlcv' | 'median_path' | 'q05_path' | 'q95_path' | 'actual_ohlcv' | 'actual_return' | 'actual_data_provenance'> {}
