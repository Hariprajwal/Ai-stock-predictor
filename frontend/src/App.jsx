import { useState, useEffect, useCallback } from 'react';
import { 
  Calendar as CalendarIcon, 
  ChevronLeft, 
  ChevronRight, 
  Search, 
  TrendingUp, 
  Sparkles, 
  Clock, 
  Info, 
  X
} from 'lucide-react';

const API_BASE = 'http://localhost:8000';

// Initial watchlist placeholder while fetching
const INITIAL_WATCHLIST = [
  { ticker: 'RELIANCE.NS', name: 'Reliance Industries', sector: 'Energy', price: 0.0, dividend_yield: 0.0 },
  { ticker: 'TCS.NS', name: 'Tata Consultancy Services', sector: 'IT', price: 0.0, dividend_yield: 0.0 },
  { ticker: 'ITC.NS', name: 'ITC Limited', sector: 'Conglomerate', price: 0.0, dividend_yield: 0.0 },
  { ticker: 'COALINDIA.NS', name: 'Coal India Ltd', sector: 'Mining', price: 0.0, dividend_yield: 0.0 }
];

export default function App() {
  const [currentDate, setCurrentDate] = useState(new Date(2026, 5, 16)); // June 16, 2026
  const [activeTab, setActiveTab] = useState('calendar');
  const [watchlist, setWatchlist] = useState([]);
  const [marketStats, setMarketStats] = useState({ cached_count: 0, universe_count: 0 });
  const [calendarEvents, setCalendarEvents] = useState([]);
  const [marketNews, setMarketNews] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [isSearching, setIsSearching] = useState(false);
  const [crawlerStatus, setCrawlerStatus] = useState(null);
  
  // Drawer States
  const [selectedStock, setSelectedStock] = useState(null);
  const [aiAnalysis, setAiAnalysis] = useState(null);
  const [selectedStockForecast, setSelectedStockForecast] = useState(null);
  const [aiProviderInfo, setAiProviderInfo] = useState({ provider: 'AI Brain', model: 'Auto-rotating' });
  const [aiLoading, setAiLoading] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  
  // Filter state
  const [eventFilter, setEventFilter] = useState('all'); // 'all', 'dividend', 'earnings'
  
  // Toast notifications
  const [toast, setToast] = useState({ message: '', show: false });

  const showToast = (message) => {
    setToast({ message, show: true });
    setTimeout(() => {
      setToast({ message: '', show: false });
    }, 4000);
  };

  const fetchWatchlist = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/stocks?limit=1000&include_universe=true`);
      if (response.ok) {
        const data = await response.json();
        setMarketStats({
          cached_count: data.cached_count || 0,
          universe_count: data.universe_count || 0
        });
        setWatchlist(data.stocks && data.stocks.length > 0 ? data.stocks : INITIAL_WATCHLIST);
      } else {
        setWatchlist(INITIAL_WATCHLIST);
      }
    } catch (e) {
      console.error('Failed to load watchlist:', e);
      setWatchlist(INITIAL_WATCHLIST);
    }
  }, []);

  const fetchCalendarData = useCallback(async (month, year) => {
    try {
      const response = await fetch(`${API_BASE}/api/calendar?month=${month}&year=${year}`);
      if (response.ok) {
        const data = await response.json();
        setCalendarEvents(data.events);
      }
    } catch (e) {
      console.error('Failed to fetch calendar data:', e);
    }
  }, []);

  const fetchMarketNews = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/news`);
      if (response.ok) {
        const data = await response.json();
        setMarketNews(data);
      }
    } catch (e) {
      console.error('Failed to fetch news:', e);
    }
  }, []);

  const fetchCrawlerStatus = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/crawl/status`);
      if (response.ok) {
        const data = await response.json();
        setCrawlerStatus(data);
      }
    } catch (e) {
      console.error('Failed to fetch crawler status:', e);
    }
  }, []);

  // Load calendar and news data on month/year changes
  useEffect(() => {
    Promise.resolve().then(() => {
      fetchCalendarData(currentDate.getMonth() + 1, currentDate.getFullYear());
      fetchMarketNews();
    });
  }, [currentDate, fetchCalendarData, fetchMarketNews]);

  // Load watchlist on mount
  useEffect(() => {
    Promise.resolve().then(() => {
      fetchWatchlist();
    });
  }, [fetchWatchlist]);

  useEffect(() => {
    Promise.resolve().then(() => {
      fetchCrawlerStatus();
    });
    const id = window.setInterval(fetchCrawlerStatus, 15000);
    return () => window.clearInterval(id);
  }, [fetchCrawlerStatus]);

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    
    setIsSearching(true);
    try {
      const response = await fetch(`${API_BASE}/api/search`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticker: searchQuery })
      });
      
      if (response.ok) {
        const stockData = await response.json();
        showToast(`Crawl complete! Found ${stockData.name}`);
        setSearchQuery('');
        
        // Add to watchlist if not present
        if (!watchlist.some(w => w.ticker === stockData.ticker)) {
          setWatchlist(prev => [
            {
              ticker: stockData.ticker,
              name: stockData.name,
              sector: stockData.sector,
              price: stockData.price,
              formatted_price: stockData.formatted_price,
              dividend_yield: stockData.dividend_yield
            },
            ...prev
          ]);
        } else {
          setWatchlist(prev => prev.map(item => item.ticker === stockData.ticker ? { ...item, ...stockData, is_cached: true } : item));
        }
        
        // Refresh calendar events
        fetchCalendarData(currentDate.getMonth() + 1, currentDate.getFullYear());
        
        // Open stock details
        openStockDetails(stockData);
      } else {
        const err = await response.json();
        showToast(`Error: ${err.detail || 'Could not crawl ticker'}`);
      }
    } catch (err) {
      console.error(err);
      showToast('Error: Failed to connect to crawler backend');
    } finally {
      setIsSearching(false);
    }
  };

  const openStockDetails = async (stock) => {
    setSelectedStock(stock);
    setIsDrawerOpen(true);
    setAiLoading(true);
    setAiAnalysis(null);
    setSelectedStockForecast(null);
    
    // Fetch full stock details from server if we just clicked a basic watchlist item
    try {
      // In case we only have watchlist item metrics, search again to ensure recent info
      const searchRes = await fetch(`${API_BASE}/api/search`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticker: stock.ticker })
      });
      if (searchRes.ok) {
        const fullStock = await searchRes.json();
        setSelectedStock(fullStock);
      }
    } catch (e) {
      console.error('Failed to reload details:', e);
    }

    try {
      const response = await fetch(`${API_BASE}/api/analyze?ticker=${stock.ticker}`);
      if (response.ok) {
        const data = await response.json();
        setAiAnalysis(data.analysis_md);
        setSelectedStockForecast(data.forecast_data);
        setAiProviderInfo({ provider: data.provider || 'AI Brain', model: data.model || 'Auto-rotating' });
      } else {
        setAiAnalysis('### Error\nFailed to generate AI analysis.');
        setSelectedStockForecast(null);
      }
    } catch (e) {
      console.error('Failed to fetch AI analysis:', e);
      setAiAnalysis('### Network Error\nFailed to connect to AI server.');
      setSelectedStockForecast(null);
    } finally {
      setAiLoading(false);
    }
  };

  // Calendar Math Helpers
  const nextMonth = () => {
    setCurrentDate(new Date(currentDate.getFullYear(), currentDate.getMonth() + 1, 1));
  };

  const prevMonth = () => {
    setCurrentDate(new Date(currentDate.getFullYear(), currentDate.getMonth() - 1, 1));
  };

  const getMonthDaysGrid = () => {
    const year = currentDate.getFullYear();
    const month = currentDate.getMonth();
    
    const firstDayIndex = new Date(year, month, 1).getDay(); // Starting day (0-6)
    const numDays = new Date(year, month + 1, 0).getDate(); // Number of days in month
    const prevMonthNumDays = new Date(year, month, 0).getDate(); // Number of days in previous month
    
    const grid = [];
    
    // Previous Month Days (Padding)
    for (let i = firstDayIndex - 1; i >= 0; i--) {
      grid.push({
        day: prevMonthNumDays - i,
        isCurrentMonth: false,
        dateString: `${month === 0 ? year - 1 : year}-${(month === 0 ? 12 : month).toString().padStart(2, '0')}-${(prevMonthNumDays - i).toString().padStart(2, '0')}`
      });
    }
    
    // Current Month Days
    for (let i = 1; i <= numDays; i++) {
      grid.push({
        day: i,
        isCurrentMonth: true,
        dateString: `${year}-${(month + 1).toString().padStart(2, '0')}-${i.toString().padStart(2, '0')}`
      });
    }
    
    // Next Month Days (Padding to fill grid of 42 cells)
    const totalCells = grid.length > 35 ? 42 : 35;
    const padding = totalCells - grid.length;
    for (let i = 1; i <= padding; i++) {
      grid.push({
        day: i,
        isCurrentMonth: false,
        dateString: `${month === 11 ? year + 1 : year}-${(month === 11 ? 1 : month + 2).toString().padStart(2, '0')}-${i.toString().padStart(2, '0')}`
      });
    }
    
    return grid;
  };

  // Custom regex markdown parser
  const renderMarkdown = (mdText) => {
    if (!mdText) return null;
    
    const lines = mdText.split('\n');
    return lines.map((line, idx) => {
      if (line.startsWith('### ')) {
        return <h3 key={idx} style={{ fontSize: '14px', marginTop: '16px', marginBottom: '8px', color: '#f3f4f6', borderBottom: '1px solid rgba(255, 255, 255, 0.05)', paddingBottom: '4px' }}>{parseBoldText(line.slice(4))}</h3>;
      }
      if (line.startsWith('## ')) {
        return <h2 key={idx} style={{ fontSize: '16px', marginTop: '20px', marginBottom: '10px', color: '#f3f4f6' }}>{parseBoldText(line.slice(3))}</h2>;
      }
      if (line.startsWith('# ')) {
        return <h1 key={idx} style={{ fontSize: '20px', marginTop: '24px', marginBottom: '12px', color: '#ffffff' }}>{parseBoldText(line.slice(2))}</h1>;
      }
      if (line.startsWith('* ') || line.startsWith('- ')) {
        return <li key={idx} style={{ marginLeft: '16px', marginBottom: '6px', fontSize: '12.5px', color: 'rgba(243, 244, 246, 0.85)' }}>{parseBoldText(line.slice(2))}</li>;
      }
      if (line.trim() === '') {
        return <div key={idx} style={{ height: '8px' }} />;
      }
      return <p key={idx} style={{ marginBottom: '10px', fontSize: '12.5px', lineHeight: '1.6', color: 'rgba(243, 244, 246, 0.85)' }}>{parseBoldText(line)}</p>;
    });
  };

  const parseBoldText = (text) => {
    const parts = text.split(/\*\*([^*]+)\*\*/g);
    return parts.map((part, index) => {
      if (index % 2 === 1) {
        return <strong key={index} style={{ color: '#eab308', fontWeight: '700' }}>{part}</strong>;
      }
      return part;
    });
  };

  const gridDays = getMonthDaysGrid();
  const monthNames = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
  ];
  
  // Filter events based on active tab/filter
  const filteredEvents = calendarEvents.filter(event => {
    if (eventFilter === 'all') return true;
    if (eventFilter === 'dividend') return event.type === 'dividend' || event.type === 'dividend_estimate';
    if (eventFilter === 'earnings') return event.type === 'earnings';
    return true;
  });

  return (
    <div className="app-container">
      
      {/* Toast Alert */}
      <div className={`toast-container ${toast.show ? 'show' : ''}`}>
        <Sparkles size={16} color="#10b981" />
        <span>{toast.message}</span>
      </div>

      {/* 1. SIDEBAR */}
      <aside className="app-sidebar">
        <div className="brand-section">
          <div className="brand-icon">₹</div>
          <div>
            <div className="brand-name">RupeeYield</div>
            <div className="brand-subtitle">NSE Calendar & AI</div>
            <div className="creator-badge">by Hari Prajwal</div>
          </div>
        </div>

        <nav className="sidebar-nav">
          <div 
            className={`nav-item ${activeTab === 'calendar' ? 'active' : ''}`}
            onClick={() => setActiveTab('calendar')}
          >
            <CalendarIcon size={18} />
            <span>Yield Calendar</span>
          </div>
        </nav>

        {/* Watchlist Section */}
        <div className="watchlist-section">
          <div className="section-title">
            <span>NSE Market Universe</span>
            <span className="market-count">{marketStats.cached_count}/{marketStats.universe_count || watchlist.length}</span>
          </div>
          
          <div className="watchlist-items">
            {watchlist.map((stock) => (
              <div 
                key={stock.ticker} 
                className="watchlist-card"
                onClick={() => openStockDetails(stock)}
              >
                <div className="watchlist-card-left">
                  <span className="ticker-label">{stock.ticker.replace('.NS', '')}</span>
                  <span className="name-label">{stock.name}</span>
                </div>
                <div className="watchlist-card-right">
                  <span className="price-label">
                    {stock.formatted_price || `₹${stock.price?.toFixed(2) || 'N/A'}`}
                  </span>
                  <span className={`yield-label ${stock.is_cached === false ? 'uncached' : ''}`}>
                    {stock.is_cached === false ? 'Crawl' : stock.dividend_yield > 0 ? `${stock.dividend_yield.toFixed(2)}%` : 'N/A'}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </aside>

      {/* 2. HEADER */}
      <header className="app-header">
        <form onSubmit={handleSearch} className="header-search">
          <Search size={18} />
          <input 
            type="text" 
            placeholder="Search Indian stocks (e.g. RELIANCE, TCS, COALINDIA)..." 
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            disabled={isSearching}
          />
          {isSearching && <div className="spinner" style={{ width: '16px', height: '16px', borderWidth: '2px' }} />}
        </form>

        <div className="header-meta">
          <div className="crawler-badge" title={crawlerStatus?.latest?.ticker || 'Background crawler'}>
            <span className={`crawler-dot ${crawlerStatus?.worker_alive ? 'live' : ''}`}></span>
            <span>
              Crawler {crawlerStatus?.worker_alive ? 'Live' : 'Idle'}
              {crawlerStatus ? ` · ${crawlerStatus.crawled}/${crawlerStatus.total}` : ''}
            </span>
          </div>
          <div className="market-badge">
            <span style={{ display: 'inline-block', width: '6px', height: '6px', borderRadius: '50%', background: '#10b981', boxShadow: '0 0 8px #10b981' }}></span>
            <span>NSE/BSE India</span>
          </div>
        </div>
      </header>

      {/* 3. MAIN DASHBOARD CONTENT */}
      <main className="app-main">
        
        {/* Left Side: Calendar Grid */}
        <section className="calendar-view">
          <div className="calendar-header">
            <div className="calendar-title-group">
              <div className="calendar-month-year">
                {monthNames[currentDate.getMonth()]} {currentDate.getFullYear()}
              </div>
              <div className="calendar-nav-buttons">
                <button className="btn-icon" onClick={prevMonth}><ChevronLeft size={16} /></button>
                <button className="btn-icon" onClick={nextMonth}><ChevronRight size={16} /></button>
              </div>
            </div>

            {/* Filter buttons */}
            <div className="calendar-filters">
              <button 
                className={`filter-btn ${eventFilter === 'all' ? 'active' : ''}`}
                onClick={() => setEventFilter('all')}
              >
                All Events
              </button>
              <button 
                className={`filter-btn ${eventFilter === 'dividend' ? 'active' : ''}`}
                onClick={() => setEventFilter('dividend')}
              >
                Dividends
              </button>
              <button 
                className={`filter-btn ${eventFilter === 'earnings' ? 'active' : ''}`}
                onClick={() => setEventFilter('earnings')}
              >
                Earnings
              </button>
            </div>
          </div>

          {/* Calendar Grid Container */}
          <div className="glass-panel" style={{ padding: '20px' }}>
            <div className="calendar-grid-header">
              <div>Sun</div>
              <div>Mon</div>
              <div>Tue</div>
              <div>Wed</div>
              <div>Thu</div>
              <div>Fri</div>
              <div>Sat</div>
            </div>

            <div className="calendar-grid">
              {gridDays.map((cell, idx) => {
                // Find events for this date
                const dayEvents = filteredEvents.filter(e => e.date === cell.dateString);
                const isToday = cell.dateString === '2026-06-16'; // Simulation matches current date

                return (
                  <div 
                    key={idx} 
                    className={`calendar-cell ${!cell.isCurrentMonth ? 'inactive' : ''} ${isToday ? 'today' : ''}`}
                  >
                    <div className="cell-day-num">{cell.day}</div>
                    
                    <div className="cell-events-container">
                      {dayEvents.map((event, eventIdx) => (
                        <div 
                          key={eventIdx}
                          className={`calendar-event-tag ${event.type}`}
                          onClick={() => openStockDetails(event)}
                        >
                          <span className="event-ticker">{event.ticker_short}</span>
                          <span className="event-desc" title={event.detail}>
                            {event.type === 'earnings' ? 'Earnings' : 'Dividend'}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Right Side: News Column */}
        <section className="news-feed-section">
          <div className="section-title">
            <span>Market News & Rumours</span>
            <Clock size={12} color="#9ca3af" />
          </div>

          <div className="news-list">
            {marketNews.length === 0 ? (
              <div style={{ padding: '20px', textAlign: 'center', color: 'var(--text-dark)' }}>
                Loading market news...
              </div>
            ) : (
              marketNews.map((news, idx) => (
                <div key={idx} className="news-card">
                  <div className="news-meta">
                    <span>{news.pub_date ? new Date(news.pub_date).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'}) : 'Today'}</span>
                    <span>Yahoo Finance</span>
                  </div>
                  <a href={news.link} target="_blank" rel="noopener noreferrer" className="news-title">
                    {news.title}
                  </a>
                  <p className="news-desc">{news.description}</p>
                  
                  {news.tickers && news.tickers.length > 0 && (
                    <div className="news-tickers">
                      {news.tickers.map((t, tIdx) => (
                        <span 
                          key={tIdx} 
                          className="news-ticker-tag"
                          onClick={() => openStockDetails(t)}
                        >
                          {t.ticker.replace('.NS', '')}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </section>
      </main>

      {/* 4. SLIDING DRAWER DETAIL PANEL */}
      <div 
        className={`drawer-backdrop ${isDrawerOpen ? 'open' : ''}`}
        onClick={() => setIsDrawerOpen(false)}
      ></div>

      <div className={`drawer-panel ${isDrawerOpen ? 'open' : ''}`}>
        {selectedStock && (
          <>
            <div className="drawer-header">
              <div className="drawer-title-group">
                <div className="drawer-ticker-row">
                  <span className="drawer-ticker">{selectedStock.ticker.replace('.NS', '')}</span>
                  <span className="drawer-sector">{selectedStock.sector}</span>
                </div>
                <span className="drawer-name">{selectedStock.name}</span>
              </div>
              <button className="btn-icon" onClick={() => setIsDrawerOpen(false)}><X size={18} /></button>
            </div>

            <div className="drawer-body">
              {/* Financial Metrics Row */}
              <div className="stats-grid">
                <div className="stat-card">
                  <span className="stat-label">Market Price</span>
                  <span className="stat-value">{selectedStock.formatted_price || `₹${selectedStock.price?.toFixed(2)}`}</span>
                </div>
                <div className="stat-card">
                  <span className="stat-label">Dividend Yield</span>
                  <span className="stat-value positive">{selectedStock.dividend_yield > 0 ? `${selectedStock.dividend_yield.toFixed(2)}%` : 'N/A'}</span>
                </div>
                <div className="stat-card">
                  <span className="stat-label">Payout Ratio</span>
                  <span className="stat-value">{selectedStock.payout_ratio > 0 ? `${selectedStock.payout_ratio.toFixed(2)}%` : 'N/A'}</span>
                </div>
                <div className="stat-card">
                  <span className="stat-label">Market Cap</span>
                  <span className="stat-value">{selectedStock.formatted_market_cap || 'N/A'}</span>
                </div>
                <div className="stat-card">
                  <span className="stat-label">PE Ratio</span>
                  <span className="stat-value">{selectedStock.pe_ratio ? selectedStock.pe_ratio.toFixed(1) : 'N/A'}</span>
                </div>
                <div className="stat-card">
                  <span className="stat-label">52W Range</span>
                  <span className="stat-value" style={{ fontSize: '11px', whiteSpace: 'nowrap' }}>
                    {selectedStock.formatted_fifty_two_low || 'N/A'} - {selectedStock.formatted_fifty_two_high || 'N/A'}
                  </span>
                </div>
              </div>
 
              {/* Forecast & Buy Meter Section */}
              {selectedStockForecast && (
                <div className="forecast-section glass-panel">
                  <div className="forecast-header">
                    <Sparkles size={16} color="var(--color-secondary)" />
                    <span>RupeeYield Catalyst Forecast</span>
                  </div>
                  
                  <div className="forecast-grid">
                    {/* Speedometer Gauge */}
                    <div className="speedometer-col">
                      <div className="speedometer-container">
                        <svg width="150" height="85" viewBox="0 0 100 50">
                          {/* Background Arc */}
                          <path d="M 10 50 A 40 40 0 0 1 90 50" fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="8" strokeLinecap="round" />
                          {/* Color Arc Gradient */}
                          <path d="M 10 50 A 40 40 0 0 1 90 50" fill="none" stroke="url(#speed-gradient)" strokeWidth="8" strokeLinecap="round" />
                          <defs>
                            <linearGradient id="speed-gradient" x1="0%" y1="0%" x2="100%" y2="0%">
                              <stop offset="0%" stopColor="var(--color-danger)" />
                              <stop offset="50%" stopColor="var(--color-secondary)" />
                              <stop offset="100%" stopColor="var(--color-primary)" />
                            </linearGradient>
                          </defs>
                          {/* Needle pointing to buy_rating */}
                          <line x1="50" y1="50" x2="50" y2="15" stroke="var(--text-main)" strokeWidth="2.5" strokeLinecap="round"
                            transform={`rotate(${(selectedStockForecast.buy_rating || 50) * 1.8 - 90} 50 50)`}
                          />
                          <circle cx="50" cy="50" r="4" fill="var(--text-main)" />
                        </svg>
                        <div className="speedometer-rating">{selectedStockForecast.buy_rating || '50'}</div>
                        <div className="speedometer-label">Buy Score</div>
                      </div>
                    </div>

                    {/* Metrics Cards */}
                  <div className="forecast-metrics">
                      <div className="forecast-metric-card">
                        <span className="metric-lbl">Ideal Buy</span>
                        <span className="metric-val text-yellow">
                          {selectedStockForecast.ideal_buy_price ? `₹${Number(selectedStockForecast.ideal_buy_price).toFixed(2)}` : 'N/A'}
                        </span>
                      </div>
                      <div className="forecast-metric-card">
                        <span className="metric-lbl">Target</span>
                        <span className="metric-val positive">
                          {selectedStockForecast.target_price ? `₹${Number(selectedStockForecast.target_price).toFixed(2)}` : 'N/A'}
                        </span>
                      </div>
                      <div className="forecast-metric-card">
                        <span className="metric-lbl">Stop Loss</span>
                        <span className="metric-val danger">
                          {selectedStockForecast.stop_loss ? `₹${Number(selectedStockForecast.stop_loss).toFixed(2)}` : 'N/A'}
                        </span>
                      </div>
                      <div className="forecast-metric-card">
                        <span className="metric-lbl">Expected profit</span>
                        <span className="metric-val positive">+{selectedStockForecast.expected_profit_pct || 0}%</span>
                      </div>
                      <div className="forecast-metric-card">
                        <span className="metric-lbl">Buy Before</span>
                        <span className="metric-val text-yellow">{selectedStockForecast.buy_before || 'N/A'}</span>
                      </div>
                      <div className="forecast-metric-card">
                        <span className="metric-lbl">Exit After</span>
                        <span className="metric-val text-muted">{selectedStockForecast.buy_after || 'N/A'}</span>
                      </div>
                      <div className="forecast-metric-card">
                        <span className="metric-lbl">Confidence</span>
                        <span className="metric-val">{selectedStockForecast.confidence || 'N/A'}%</span>
                      </div>
                    </div>
                  </div>

                  <div className="forecast-summary-box">
                    <strong>AI Catalyst View:</strong> {selectedStockForecast.forecast || 'No summary available.'}
                    {selectedStockForecast.catalyst && (
                      <div className="forecast-catalyst">
                        <Info size={12} />
                        <span>{selectedStockForecast.catalyst} · {selectedStockForecast.time_horizon || 'short term'}</span>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Dividends History list */}
              {selectedStock.dividends_history && selectedStock.dividends_history.length > 0 && (
                <div className="timeline-section">
                  <div className="section-title">
                    <span>Dividend History</span>
                    <TrendingUp size={12} color="#10b981" />
                  </div>
                  <div className="timeline-items">
                    {selectedStock.dividends_history.slice(0, 5).map((div, dIdx) => (
                      <div key={dIdx} className="timeline-row">
                        <span className="timeline-date">{new Date(div.date).toLocaleDateString('en-IN', { year: 'numeric', month: 'long', day: 'numeric' })}</span>
                        <span className="timeline-amount">₹{div.amount.toFixed(2)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* AI Analysis Panel */}
              <div className="ai-section">
                <div className="ai-header-row">
                  <div className="ai-title">
                    <Sparkles size={16} color="#eab308" />
                    <span>{aiProviderInfo.provider} AI Analysis</span>
                  </div>
                  <span className="ai-badge">{aiProviderInfo.model}</span>
                </div>

                {aiLoading ? (
                  <div className="ai-loading">
                    <div className="spinner"></div>
                    <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                      Evaluating fundamentals & sentiment via key-rotating AI Brain...
                    </span>
                  </div>
                ) : (
                  <div className="ai-content">
                    {renderMarkdown(aiAnalysis)}
                  </div>
                )}
              </div>
            </div>
          </>
        )}
      </div>

    </div>
  );
}
