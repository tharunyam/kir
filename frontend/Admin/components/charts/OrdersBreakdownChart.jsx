import React from 'react';
import { PieChart, Pie, Cell, ResponsiveContainer } from 'recharts';

const OrdersBreakdownChart = ({ data }) => {
  const chartData = [
    { name: 'Completed', value: data.completed_orders || 0, color: '#28a745' },
    { name: 'Active', value: data.active_orders || 0, color: '#007bff' },
    { name: 'Pending', value: data.pending_orders || 0, color: '#ffc107' },
    { name: 'Cancelled', value: data.cancelled_orders || 0, color: '#dc3545' }
  ].filter(item => item.value > 0);

  const total = chartData.reduce((sum, item) => sum + item.value, 0);

  return (
    <div className="orders-breakdown-compact">
      <h3>Orders Breakdown</h3>
      <div className="breakdown-content">
        <div className="breakdown-chart">
          <ResponsiveContainer width="100%" height={140}>
            <PieChart>
              <Pie
                data={chartData}
                cx="50%"
                cy="50%"
                innerRadius={35}
                outerRadius={60}
                fill="#8884d8"
                dataKey="value"
                strokeWidth={0}
              >
                {chartData.map((entry, index) => (
                  <Cell key={`cell-${index}`} fill={entry.color} />
                ))}
              </Pie>
            </PieChart>
          </ResponsiveContainer>
          <div className="chart-center-label">
            <div className="total-orders">{total}</div>
            <div className="total-label">Total</div>
          </div>
        </div>
        <div className="breakdown-stats">
          {chartData.map((item, index) => (
            <div key={index} className="stat-row">
              <div className="stat-info">
                <span className="stat-dot" style={{ background: item.color }}></span>
                <span className="stat-name">{item.name}</span>
              </div>
              <div className="stat-values">
                <span className="stat-count">{item.value}</span>
                <span className="stat-percent">{((item.value / total) * 100).toFixed(0)}%</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default OrdersBreakdownChart;
