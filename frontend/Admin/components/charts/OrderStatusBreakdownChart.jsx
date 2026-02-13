import React from 'react';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts';

const OrderStatusBreakdownChart = ({ data }) => {
  const chartData = data.map(status => {
    const statusName = status.status === 'preparing' ? 'Active' : 
                       status.status.charAt(0).toUpperCase() + status.status.slice(1);
    
    return {
      name: statusName,
      value: status.count,
      amount: status.total_amount,
      color: status.status === 'delivered' ? '#28a745' : 
             status.status === 'completed' ? '#007bff' : 
             status.status === 'cancelled' ? '#dc3545' : 
             status.status === 'active' ? '#ffc107' : 
             status.status === 'preparing' ? '#ffc107' : '#6c757d'
    };
  });

  return (
    <div className="chart-box" style={{ 
      background: 'white', 
      padding: '16px', 
      borderRadius: '12px', 
      height: 'auto',
      boxShadow: '0 2px 8px rgba(0, 0, 0, 0.08)'
    }}>
      <h3 style={{ 
        fontSize: '16px', 
        fontWeight: '700', 
        marginBottom: '16px',
        color: '#1a1a2e'
      }}>Order Status Breakdown</h3>
      
      <div style={{ 
        display: 'flex',
        alignItems: 'center',
        gap: '24px'
      }}>
        <div style={{ flex: '0 0 200px' }}>
          <ResponsiveContainer width={200} height={200}>
            <PieChart>
              <Pie
                data={chartData}
                cx="50%"
                cy="50%"
                outerRadius={90}
                fill="#8884d8"
                dataKey="value"
              >
                {chartData.map((entry, index) => (
                  <Cell key={`cell-${index}`} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip 
                formatter={(value, name) => [value, 'Orders']}
                contentStyle={{ 
                  backgroundColor: 'rgba(255, 255, 255, 0.95)', 
                  border: '1px solid #e9ecef', 
                  borderRadius: '8px',
                  fontSize: '12px'
                }}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>
        
        <div style={{ 
          flex: 1,
          display: 'flex',
          flexDirection: 'column',
          gap: '8px'
        }}>
          {chartData.map((item, index) => (
            <div key={index} style={{ 
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              fontSize: '12px',
              padding: '6px 0'
            }}>
              <span style={{ 
                display: 'inline-block', 
                width: '12px', 
                height: '12px', 
                backgroundColor: item.color, 
                borderRadius: '2px',
                flexShrink: 0
              }}></span>
              <span style={{ fontWeight: '600', color: '#2A2C41', minWidth: '80px' }}>
                {item.name}:
              </span>
              <span style={{ color: '#666', fontWeight: '600' }}>{item.value}</span>
              <span style={{ color: '#F55D00', fontWeight: '700', marginLeft: 'auto' }}>
                ₹{(item.amount / 1000).toFixed(1)}k
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default OrderStatusBreakdownChart;
